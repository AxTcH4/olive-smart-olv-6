package ma.olivesmart.analysisservice.services;

import ma.olivesmart.analysisservice.entities.AnalysisAcquisitionReference;
import ma.olivesmart.analysisservice.entities.AnalysisJob;
import ma.olivesmart.analysisservice.config.MessagingProperties;
import ma.olivesmart.analysisservice.domains.AnalysisStatus;
import ma.olivesmart.analysisservice.entities.ChangeIndicators;
import ma.olivesmart.analysisservice.exceptions.AnalysisFailureException;
import ma.olivesmart.analysisservice.integrations.ChangeDetectionClient;
import ma.olivesmart.analysisservice.integrations.DeclineRiskClient;
import ma.olivesmart.analysisservice.integrations.ImageProcessingClient;
import ma.olivesmart.analysisservice.integrations.ImageryProviderClient;
import ma.olivesmart.analysisservice.integrations.RemoteCalls;
import ma.olivesmart.analysisservice.integrations.TreeTrackingClient;
import ma.olivesmart.analysisservice.integrations.dto.AcquisitionCandidate;
import ma.olivesmart.analysisservice.integrations.dto.AcquisitionRefDTO;
import ma.olivesmart.analysisservice.integrations.dto.ChangeDetectionRequestDTO;
import ma.olivesmart.analysisservice.integrations.dto.ChangeDetectionResultDTO;
import ma.olivesmart.analysisservice.integrations.dto.ObservationBatchDTO;
import ma.olivesmart.analysisservice.integrations.dto.ProcessingJobRequestDTO;
import ma.olivesmart.analysisservice.integrations.dto.ProcessingResultDTO;
import ma.olivesmart.analysisservice.integrations.dto.RiskAssessmentDTO;
import ma.olivesmart.analysisservice.integrations.dto.RiskEvaluationResultDTO;
import ma.olivesmart.analysisservice.integrations.dto.SnapshotDTO;
import ma.olivesmart.analysisservice.repositories.AnalysisAcquisitionReferenceRepository;
import ma.olivesmart.analysisservice.repositories.AnalysisJobRepository;
import ma.olivesmart.analysisservice.repositories.ChangeIndicatorsRepository;
import io.micrometer.core.instrument.MeterRegistry;
import io.micrometer.core.instrument.Timer;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.boot.context.event.ApplicationReadyEvent;
import org.springframework.context.event.EventListener;
import org.springframework.stereotype.Service;

import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.time.Instant;
import java.util.*;
import java.util.stream.Collectors;

/**
 * Exécution d'une analyse (rapport, figures 15 et 16) : PENDING -> RUNNING -> COMPLETED ou FAILED.
 * Chaque étape qui échoue arrête le job avec un failureCode ; le client suit l'avancement par polling.
 */
@Service
public class AnalysisOrchestrator {

    private static final Logger log = LoggerFactory.getLogger(AnalysisOrchestrator.class);

    private final AnalysisJobRepository jobRepository;
    private final AnalysisAcquisitionReferenceRepository acquisitionRepository;
    private final ChangeIndicatorsRepository indicatorsRepository;
    private final ImageryProviderClient imageryProvider;
    private final ImageProcessingClient imageProcessingClient;
    private final TreeTrackingClient treeTrackingClient;
    private final ChangeDetectionClient changeDetectionClient;
    private final DeclineRiskClient declineRiskClient;
    private final RemoteCalls remoteCalls;
    private final MessagingProperties messagingProperties;
    private final MeterRegistry meterRegistry;
    private final Instant startedAt = Instant.now();

    public AnalysisOrchestrator(AnalysisJobRepository jobRepository,
                                AnalysisAcquisitionReferenceRepository acquisitionRepository,
                                ChangeIndicatorsRepository indicatorsRepository,
                                ImageryProviderClient imageryProvider,
                                ImageProcessingClient imageProcessingClient,
                                TreeTrackingClient treeTrackingClient,
                                ChangeDetectionClient changeDetectionClient,
                                DeclineRiskClient declineRiskClient,
                                RemoteCalls remoteCalls,
                                MessagingProperties messagingProperties,
                                MeterRegistry meterRegistry) {
        this.jobRepository = jobRepository;
        this.acquisitionRepository = acquisitionRepository;
        this.indicatorsRepository = indicatorsRepository;
        this.imageryProvider = imageryProvider;
        this.imageProcessingClient = imageProcessingClient;
        this.treeTrackingClient = treeTrackingClient;
        this.changeDetectionClient = changeDetectionClient;
        this.declineRiskClient = declineRiskClient;
        this.remoteCalls = remoteCalls;
        this.messagingProperties = messagingProperties;
        this.meterRegistry = meterRegistry;
    }

    /** Exécution synchrone : appelée par le consommateur RabbitMQ ou par l'exécuteur local. */
    public void run(UUID jobId, Map<String, Object> parcelGeometry) {
        AnalysisJob job = jobRepository.findById(jobId).orElseThrow();
        job.setStatus(AnalysisStatus.RUNNING);
        job.setStartedAt(Instant.now());
        job = jobRepository.save(job);
        try {
            execute(job, parcelGeometry);
            job.setStatus(AnalysisStatus.COMPLETED);
        } catch (AnalysisFailureException e) {
            log.warn("Analyse {} en échec : {} - {}", jobId, e.getFailureCode(), e.getMessage());
            job.setStatus(AnalysisStatus.FAILED);
            job.setFailureCode(e.getFailureCode());
            job.setStatusMessage(truncate(e.getMessage()));
        } catch (RuntimeException e) {
            log.error("Analyse {} interrompue par une erreur inattendue", jobId, e);
            job.setStatus(AnalysisStatus.FAILED);
            job.setFailureCode("INTERNAL_ERROR");
            job.setStatusMessage(truncate(e.getMessage()));
        }
        job.setCompletedAt(Instant.now());
        jobRepository.save(job);
        recordMetrics(job);
    }

    /** Métriques Prometheus : analyses terminées par statut et code d'échec, durée d'exécution. */
    private void recordMetrics(AnalysisJob job) {
        String status = job.getStatus().name();
        String failureCode = job.getFailureCode() == null ? "none" : job.getFailureCode();
        meterRegistry.counter("olivesmart.analysis.jobs", "status", status, "failure_code", failureCode).increment();
        if (job.getStartedAt() != null) {
            Timer.builder("olivesmart.analysis.duration")
                    .description("Durée d'exécution d'une analyse, de RUNNING à la fin")
                    .tag("status", status)
                    .register(meterRegistry)
                    .record(Duration.between(job.getStartedAt(), job.getCompletedAt()));
        }
    }

    private void execute(AnalysisJob job, Map<String, Object> parcelGeometry) {
        // 1. acquisitions de la période (Copernicus ou archive locale)
        List<AcquisitionCandidate> candidates = imageryProvider.findAcquisitions(parcelGeometry, job.getDateFrom(), job.getDateTo());
        // rapport, UC-01 : sans acquisition exploitable, le job se termine avec un résultat métier explicite ;
        // FAILED est réservé à l'échec d'un worker ou d'une source
        if (candidates.isEmpty()) {
            job.setStatusMessage("Aucune image disponible pour cette parcelle et cette période : aucun indicateur produit.");
            return;
        }
        List<AcquisitionRefDTO> acquisitions = candidates.stream()
                .map(c -> new AcquisitionRefDTO(acquisitionId(c, job.getParcelId()), c.acquisitionDate(), c.source(), c.sourceReference(), c.imageReference()))
                .toList();
        acquisitionRepository.saveAll(acquisitions.stream()
                .map(a -> new AnalysisAcquisitionReference(job.getId(), a.acquisitionId())).toList());

        // 2. détection des couronnes par l'Image Processing Worker
        ProcessingResultDTO processing = remoteCalls.data("IMAGE_PROCESSING", () -> imageProcessingClient.process(job.getId(),
                new ProcessingJobRequestDTO(job.getParcelId(), parcelGeometry, acquisitions)));

        // 3. suivi des arbres par Tree Tracking, une acquisition après l'autre (ordre chronologique)
        for (ObservationBatchDTO batch : processing.batches()) {
            if (batch.observations() == null || batch.observations().isEmpty()) {
                continue; // aucune couronne détectée sur cette image : rien à suivre (Tree Tracking refuse un lot vide)
            }
            try {
                remoteCalls.data("TREE_TRACKING", () -> treeTrackingClient.submitObservations(batch.acquisitionId(), batch.withParcel(job.getParcelId())));
            } catch (ma.olivesmart.analysisservice.exceptions.AnalysisFailureException e) {
                if (!"ACQUISITION_CONFLICT".equals(e.getFailureCode())) {
                    throw e;
                }
                log.info("Acquisition {} déjà enregistrée dans Tree Tracking : on poursuit avec les observations existantes.", batch.acquisitionId());
            }
        }
        if (candidates.size() < 2) {
            int detected = processing.batches().stream().mapToInt(b -> b.observations().size()).sum();
            job.setStatusMessage(detected + " arbre(s) détecté(s) et suivi(s). Une seule image sur la période : il en faut au "
                    + "moins deux pour mesurer un changement, aucun indicateur produit.");
            return;
        }
        Set<UUID> jobAcquisitions = acquisitions.stream().map(AcquisitionRefDTO::acquisitionId).collect(Collectors.toSet());
        List<SnapshotDTO> snapshots = remoteCalls.data("TREE_TRACKING", () -> treeTrackingClient.getSnapshots(job.getParcelId()));
        Map<UUID, List<ChangeDetectionRequestDTO.SnapshotRef>> byTree = new LinkedHashMap<>();
        for (SnapshotDTO s : snapshots == null ? List.<SnapshotDTO>of() : snapshots) {
            if (jobAcquisitions.contains(s.acquisitionId())) {
                byTree.computeIfAbsent(s.treeId(), k -> new ArrayList<>())
                        .add(new ChangeDetectionRequestDTO.SnapshotRef(s.acquisitionId(), s.observationId()));
            }
        }
        if (byTree.isEmpty()) {
            throw new AnalysisFailureException("NO_TRACKED_TREE", "Aucun arbre suivi sur les images de la période.");
        }

        // 4. indicateurs de changement par le Change Detection Worker
        List<ChangeDetectionRequestDTO.TreeSnapshots> trees = byTree.entrySet().stream()
                .map(e -> new ChangeDetectionRequestDTO.TreeSnapshots(e.getKey(), e.getValue())).toList();
        ChangeDetectionResultDTO detection = remoteCalls.data("CHANGE_DETECTION",
                () -> changeDetectionClient.detect(new ChangeDetectionRequestDTO(job.getId(), trees)));
        job.setModelVersion(detection.modelVersion());
        Instant computedAt = Instant.now();
        List<ChangeIndicators> indicators = detection.indicators().stream().map(i -> {
            ChangeIndicators entity = new ChangeIndicators();
            entity.setJobId(job.getId());
            entity.setTreeId(i.treeId());
            entity.setChangeScore(i.changeScore());
            entity.setCrownAreaVariation(i.crownAreaVariation());
            entity.setVegetationVariation(i.vegetationVariation());
            entity.setQualityStatus(i.qualityStatus());
            entity.setReliable(Boolean.TRUE.equals(i.reliable()));
            entity.setComputedAt(computedAt);
            return entity;
        }).toList();
        indicatorsRepository.saveAll(indicators);

        // 5. évaluation du risque par Decline Risk
        if (indicators.isEmpty()) {
            job.setStatusMessage("Aucun arbre comparable entre les dates de la période.");
            return;
        }
        RiskAssessmentDTO riskRequest = new RiskAssessmentDTO(job.getId(), job.getParcelId(),
                candidates.get(candidates.size() - 1).acquisitionDate(),
                indicators.stream().map(i -> new RiskAssessmentDTO.Indicator(i.getTreeId(), i.getChangeScore(),
                        i.getCrownAreaVariation(), i.getVegetationVariation(), i.getReliable(), i.getQualityStatus())).toList());
        RiskEvaluationResultDTO risk = remoteCalls.data("DECLINE_RISK", () -> declineRiskClient.evaluate(riskRequest));
        job.setStatusMessage(indicators.size() + " arbre(s) comparé(s), " + risk.evaluatedCount() + " évalué(s), "
                + risk.inspectionCandidateCount() + " à inspecter.");
    }

    /**
     * Même image et même parcelle, même identifiant : une acquisition réutilisée par plusieurs analyses de la parcelle
     * garde son identité. La parcelle fait partie de la clé, car Tree Tracking rattache une acquisition à une seule
     * parcelle : sans elle, une deuxième parcelle sur la même image retomberait sur l'acquisition de la première.
     */
    static UUID acquisitionId(AcquisitionCandidate candidate, UUID parcelId) {
        String key = candidate.source() + ":" + candidate.sourceReference() + ":" + candidate.acquisitionDate() + ":" + parcelId;
        return UUID.nameUUIDFromBytes(key.getBytes(StandardCharsets.UTF_8));
    }

    /**
     * Au démarrage, un job RUNNING commencé avant le redémarrage ne sera jamais terminé : on le marque en échec.
     * Un job PENDING attend encore son message dans RabbitMQ ; sans broker, il est perdu et passe aussi en échec.
     */
    @EventListener(ApplicationReadyEvent.class)
    public void failInterruptedJobs() {
        List<AnalysisJob> interrupted = jobRepository.findByStatusIn(AnalysisJobService.ACTIVE).stream()
                .filter(job -> job.getStatus() == AnalysisStatus.RUNNING
                        ? job.getStartedAt() == null || job.getStartedAt().isBefore(startedAt)
                        : !messagingProperties.isEnabled())
                .toList();
        for (AnalysisJob job : interrupted) {
            job.setStatus(AnalysisStatus.FAILED);
            job.setFailureCode("INTERRUPTED");
            job.setStatusMessage("Le service a redémarré pendant l'analyse ; relancer la demande.");
            job.setCompletedAt(Instant.now());
        }
        jobRepository.saveAll(interrupted);
    }

    private static String truncate(String message) {
        return message == null ? null : message.substring(0, Math.min(message.length(), 1000));
    }
}
