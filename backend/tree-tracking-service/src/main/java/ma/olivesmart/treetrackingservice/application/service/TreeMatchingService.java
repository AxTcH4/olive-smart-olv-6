package ma.olivesmart.treetrackingservice.application.service;

import lombok.RequiredArgsConstructor;
import ma.olivesmart.treetrackingservice.application.result.MatchResult;
import ma.olivesmart.treetrackingservice.application.result.TrackingResult;
import ma.olivesmart.treetrackingservice.domain.exception.*;
import ma.olivesmart.treetrackingservice.domain.model.*;
import ma.olivesmart.treetrackingservice.domain.service.HungarianAssignment;
import ma.olivesmart.treetrackingservice.infrastructure.repository.*;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.time.LocalDate;
import java.util.*;

@Service
@RequiredArgsConstructor
public class TreeMatchingService {

    private static final double MAX_DISTANCE_M = 3.0;
    private static final double MIN_SCORE = 0.3;
    private static final double DUPLICATE_IOU = 0.8;

    private final AcquisitionRepository acquisitions;
    private final TreeRepository trees;
    private final TreeObservationRepository observations;
    private final TreeSnapshotRepository snapshots;
    private final TreeCorrespondenceRepository correspondences;

    @Transactional
    public TrackingResult match(Long parcelId, LocalDate date, List<List<List<List<Double>>>> crowns) {
        acquisitions.findFirstByParcelIdOrderByAcquisitionDateDesc(parcelId).ifPresent(last -> {
            if (!date.isAfter(last.getAcquisitionDate())) {
                throw new AcquisitionConflictException(
                        "Acquisition date must be after " + last.getAcquisitionDate());
            }
        });
        Acquisition acquisition = new Acquisition();
        acquisition.setParcelId(parcelId);
        acquisition.setAcquisitionDate(date);
        Tracked tracked = track(acquisition, date, crowns, trees.findByParcelId(parcelId), t -> t.setParcelId(parcelId), null);
        return new TrackingResult(tracked.acquisition().getId(), tracked.results());
    }

    /** Result of one tracking run: the saved acquisition, the match results and the saved snapshots (same order). */
    public record Tracked(Acquisition acquisition, List<MatchResult> results, List<TreeSnapshot> snapshots) {}

    /** Producer-supplied fields of one observation (UUID contract); null entries for the legacy flow. */
    public record Extra(UUID observationId, Double crownArea, String vegetationIndices) {}

    /**
     * Shared matching core (behaviour unchanged from the original match()): duplicate check, Hungarian assignment
     * against the latest snapshot of every known tree, then persistence of acquisition, trees, observations,
     * snapshots and correspondences.
     */
    Tracked track(Acquisition acquisition, LocalDate date, List<List<List<List<Double>>>> crowns,
                  List<Tree> known, java.util.function.Consumer<Tree> initNewTree, List<Extra> extras) {
        List<CrownGeometry> current = crowns.stream().map(CrownGeometry::fromCoordinates).toList();
        for (int i = 0; i < current.size(); i++) {
            for (int j = i + 1; j < current.size(); j++) {
                if (current.get(i).iou(current.get(j)) > DUPLICATE_IOU) {
                    throw new InvalidObservationException("Duplicate observations: " + i + " and " + j);
                }
            }
        }

        List<CrownGeometry> previous = known.stream()
                .map(t -> snapshots.findByTreeTreeIdOrderByAcquisitionAcquisitionDateDesc(t.getTreeId()).get(0))
                .map(s -> CrownGeometry.fromWkt(s.getObservation().getCrownWkt()))
                .toList();

        int n = Math.max(current.size(), known.size());
        double[][] score = new double[n][n];
        double[][] cost = new double[n][n];
        for (double[] row : cost) Arrays.fill(row, 1.0);
        for (int i = 0; i < current.size(); i++) {
            for (int j = 0; j < known.size(); j++) {
                double distance = current.get(i).distanceMeters(previous.get(j));
                if (distance > MAX_DISTANCE_M) continue;
                double s = 0.5 * current.get(i).iou(previous.get(j)) + 0.5 * (1 - distance / MAX_DISTANCE_M);
                if (s >= MIN_SCORE) {
                    score[i][j] = s;
                    cost[i][j] = 1 - s;
                }
            }
        }
        int[] assignment = HungarianAssignment.solve(cost);

        acquisition = acquisitions.save(acquisition);

        List<MatchResult> results = new ArrayList<>();
        List<TreeSnapshot> saved = new ArrayList<>();
        for (int i = 0; i < current.size(); i++) {
            CrownGeometry crown = current.get(i);
            int j = assignment[i];
            boolean matched = j < known.size() && score[i][j] > 0;

            Tree tree;
            if (matched) {
                tree = known.get(j);
            } else {
                tree = new Tree();
                initNewTree.accept(tree);
                tree.setFirstSeen(date);
            }
            tree.setLastSeen(date);
            tree = trees.save(tree);

            TreeObservation observation = new TreeObservation();
            observation.setAcquisition(acquisition);
            observation.setCrownWkt(crown.polygon().toText());
            observation.setCentroidLongitude(crown.polygon().getCentroid().getX());
            observation.setCentroidLatitude(crown.polygon().getCentroid().getY());
            if (extras != null) {
                Extra x = extras.get(i);
                observation.setExternalId(x.observationId());
                observation.setCrownArea(x.crownArea());
                observation.setVegetationIndices(x.vegetationIndices());
            }
            observation = observations.save(observation);

            TreeSnapshot snapshot = new TreeSnapshot();
            snapshot.setTree(tree);
            snapshot.setAcquisition(acquisition);
            snapshot.setObservation(observation);
            snapshot = snapshots.save(snapshot);
            saved.add(snapshot);

            Double distance = null, iou = null, matchingScore = null;
            if (matched) {
                distance = crown.distanceMeters(previous.get(j));
                iou = crown.iou(previous.get(j));
                matchingScore = score[i][j];

                TreeCorrespondence correspondence = new TreeCorrespondence();
                correspondence.setTree(tree);
                correspondence.setObservation(observation);
                correspondence.setDistanceMeters(distance);
                correspondence.setCrownIou(iou);
                correspondence.setMatchingScore(matchingScore);
                correspondences.save(correspondence);
            }
            results.add(new MatchResult(i, tree.getTreeId(), snapshot.getId(), !matched,
                    distance, iou, matchingScore));
        }
        return new Tracked(acquisition, results, saved);
    }

    /**
     * Table 29 POST /internal/acquisitions/{acquisitionId}/observations (UUID contract). The acquisition is known when
     * already registered; otherwise it is registered from the batch metadata (Table 23 acquisition columns) provided
     * the batch names its parcel. The PDF defines no parcel in the batch and no other registration path, so an
     * unregistered acquisition without parcelId is "unknown" (404, UC-03).
     */
    @Transactional
    public Tracked ingest(UUID acquisitionId, UUID parcelId, LocalDate date, String source, String sourceReference,
                          String imageReference, List<List<List<List<Double>>>> crowns, List<Extra> extras) {
        for (Extra x : extras) {
            if (observations.existsByExternalId(x.observationId())) {
                throw new AcquisitionConflictException("Observation already recorded: " + x.observationId());
            }
        }
        Acquisition acquisition = acquisitions.findByExternalId(acquisitionId).orElse(null);
        if (acquisition != null) {
            if (observations.existsByAcquisitionId(acquisition.getId())) {
                throw new AcquisitionConflictException("Observations already recorded for acquisition " + acquisitionId);
            }
            if (!acquisition.getAcquisitionDate().equals(date)) {
                throw new InvalidObservationException("acquisitionDate differs from the registered acquisition");
            }
        } else {
            if (parcelId == null) throw new AcquisitionNotFoundException();
            acquisitions.findFirstByParcelRefOrderByAcquisitionDateDesc(parcelId).ifPresent(last -> {
                if (!date.isAfter(last.getAcquisitionDate())) {
                    throw new AcquisitionConflictException("Acquisition date must be after " + last.getAcquisitionDate());
                }
            });
            acquisition = new Acquisition();
            acquisition.setExternalId(acquisitionId);
            acquisition.setParcelRef(parcelId);
            acquisition.setAcquisitionDate(date);
            acquisition.setSource(source);
            acquisition.setSourceReference(sourceReference);
            acquisition.setImageReference(imageReference);
        }
        UUID parcel = acquisition.getParcelRef();
        return track(acquisition, date, crowns, trees.findByParcelRef(parcel), t -> t.setParcelRef(parcel), extras);
    }

    @Transactional(readOnly = true)
    public List<TreeSnapshot> history(String treeId) {
        if (!trees.existsById(treeId)) throw new TreeNotFoundException();
        return snapshots.findByTreeTreeIdOrderByAcquisitionAcquisitionDateDesc(treeId);
    }
}