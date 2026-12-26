package ma.olivesmart.analysisservice.services;

import ma.olivesmart.analysisservice.exceptions.AnalysisFailureException;
import ma.olivesmart.analysisservice.exceptions.AnalysisJobAlreadyFinishedException;
import ma.olivesmart.analysisservice.exceptions.AnalysisJobAlreadyRunningException;
import ma.olivesmart.analysisservice.exceptions.AnalysisJobNotCompletedException;
import ma.olivesmart.analysisservice.exceptions.AnalysisJobNotFoundException;
import ma.olivesmart.analysisservice.exceptions.InvalidAnalysisPeriodException;
import ma.olivesmart.analysisservice.exceptions.InvalidFinalStatusException;
import ma.olivesmart.analysisservice.exceptions.InvalidParcelException;
import ma.olivesmart.analysisservice.exceptions.ParcelNotFoundException;
import ma.olivesmart.analysisservice.exceptions.UserServiceUnavailableException;
import ma.olivesmart.analysisservice.entities.AnalysisJob;
import ma.olivesmart.analysisservice.domains.AnalysisStatus;
import ma.olivesmart.analysisservice.entities.ChangeIndicators;
import ma.olivesmart.analysisservice.integrations.ParcelClient;
import ma.olivesmart.analysisservice.integrations.RemoteCalls;
import ma.olivesmart.analysisservice.integrations.dto.ParcelDTO;
import ma.olivesmart.analysisservice.repositories.AnalysisJobRepository;
import ma.olivesmart.analysisservice.repositories.ChangeIndicatorsRepository;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.time.Instant;
import java.time.LocalDate;
import java.util.EnumSet;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.UUID;

/** Création et consultation des jobs d'analyse (UC-03). L'exécution est dans AnalysisOrchestrator. */
@Service
public class AnalysisJobService {

    static final EnumSet<AnalysisStatus> ACTIVE = EnumSet.of(AnalysisStatus.PENDING, AnalysisStatus.RUNNING);

    private final AnalysisJobRepository jobRepository;
    private final ChangeIndicatorsRepository indicatorsRepository;
    private final ParcelClient parcelClient;
    private final RemoteCalls remoteCalls;

    public AnalysisJobService(AnalysisJobRepository jobRepository, ChangeIndicatorsRepository indicatorsRepository,
                              ParcelClient parcelClient, RemoteCalls remoteCalls) {
        this.jobRepository = jobRepository;
        this.indicatorsRepository = indicatorsRepository;
        this.parcelClient = parcelClient;
        this.remoteCalls = remoteCalls;
    }

    /** Job créé (PENDING) et géométrie de la parcelle à transmettre à l'orchestrateur. */
    public record CreatedJob(AnalysisJob job, Map<String, Object> parcelGeometry) {
    }

    public CreatedJob create(UUID parcelId, LocalDate dateFrom, LocalDate dateTo, UUID createdBy) {
        if (dateFrom.isAfter(dateTo)) {
            throw new InvalidAnalysisPeriodException("dateFrom doit être antérieure ou égale à dateTo.");
        }
        ParcelDTO parcel = fetchParcel(parcelId);
        if (jobRepository.existsByParcelIdAndDateFromAndDateToAndStatusIn(parcelId, dateFrom, dateTo, ACTIVE)) {
            throw new AnalysisJobAlreadyRunningException("Une analyse est déjà en cours pour cette parcelle et cette période.");
        }
        AnalysisJob job = new AnalysisJob();
        job.setParcelId(parcelId);
        job.setDateFrom(dateFrom);
        job.setDateTo(dateTo);
        job.setStatus(AnalysisStatus.PENDING);
        job.setCreatedBy(createdBy);
        job.setCreatedAt(Instant.now());
        return new CreatedJob(jobRepository.save(job), parcel.geometry());
    }

    @Transactional(readOnly = true)
    public AnalysisJob get(UUID jobId) {
        return find(jobId);
    }

    @Transactional(readOnly = true)
    public Optional<AnalysisJob> findOptional(UUID jobId) {
        return jobRepository.findById(jobId);
    }

    /** Géométrie de la parcelle, relue dans user-service au moment de l'exécution. */
    public Map<String, Object> parcelGeometry(UUID parcelId) {
        return fetchParcel(parcelId).geometry();
    }

    /** Termine un job en échec avant son exécution (broker ou parcelle indisponible). */
    @Transactional
    public void fail(UUID jobId, String failureCode, String message) {
        jobRepository.findById(jobId).ifPresent(job -> {
            job.setStatus(AnalysisStatus.FAILED);
            job.setFailureCode(failureCode);
            job.setStatusMessage(message);
            job.setCompletedAt(Instant.now());
        });
    }

    @Transactional(readOnly = true)
    public List<AnalysisJob> list(UUID parcelId, AnalysisStatus status) {
        return jobRepository.search(parcelId, status);
    }

    @Transactional(readOnly = true)
    public List<ChangeIndicators> results(UUID jobId) {
        AnalysisJob job = find(jobId);
        if (job.getStatus() != AnalysisStatus.COMPLETED) {
            throw new AnalysisJobNotCompletedException("L'analyse n'est pas terminée (statut " + job.getStatus() + ").");
        }
        return indicatorsRepository.findByJobIdOrderByChangeScoreDesc(jobId);
    }

    /** Fin de traitement signalée par un composant interne (rapport, tableau 30). */
    @Transactional
    public AnalysisJob complete(UUID jobId, AnalysisStatus status, String failureCode, String statusMessage) {
        if (status != AnalysisStatus.COMPLETED && status != AnalysisStatus.FAILED) {
            throw new InvalidFinalStatusException("Le statut final doit être COMPLETED ou FAILED.");
        }
        AnalysisJob job = find(jobId);
        if (!ACTIVE.contains(job.getStatus())) {
            throw new AnalysisJobAlreadyFinishedException("L'analyse est déjà terminée (" + job.getStatus() + ").");
        }
        job.setStatus(status);
        job.setCompletedAt(Instant.now());
        job.setFailureCode(status == AnalysisStatus.FAILED ? (failureCode != null ? failureCode : "REPORTED_FAILURE") : null);
        job.setStatusMessage(statusMessage);
        return job;
    }

    private AnalysisJob find(UUID jobId) {
        return jobRepository.findById(jobId)
                .orElseThrow(() -> new AnalysisJobNotFoundException("Analyse introuvable : " + jobId));
    }

    private ParcelDTO fetchParcel(UUID parcelId) {
        ParcelDTO parcel;
        try {
            parcel = remoteCalls.data("USER_SERVICE", () -> parcelClient.getParcel(parcelId));
        } catch (AnalysisFailureException e) {
            if (e.getFailureCode().endsWith("_HTTP_404") || e.getFailureCode().contains("NOT_FOUND")) {
                throw new ParcelNotFoundException("Parcelle introuvable : " + parcelId);
            }
            throw new UserServiceUnavailableException(e.getMessage());
        }
        if (parcel == null || parcel.geometry() == null) {
            throw new InvalidParcelException("La parcelle n'a pas de géométrie.");
        }
        return parcel;
    }
}
