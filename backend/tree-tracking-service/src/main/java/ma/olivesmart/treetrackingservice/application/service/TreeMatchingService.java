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

        List<CrownGeometry> current = crowns.stream().map(CrownGeometry::fromCoordinates).toList();
        for (int i = 0; i < current.size(); i++) {
            for (int j = i + 1; j < current.size(); j++) {
                if (current.get(i).iou(current.get(j)) > DUPLICATE_IOU) {
                    throw new InvalidObservationException("Duplicate observations: " + i + " and " + j);
                }
            }
        }

        List<Tree> known = trees.findByParcelId(parcelId);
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

        Acquisition acquisition = new Acquisition();
        acquisition.setParcelId(parcelId);
        acquisition.setAcquisitionDate(date);
        acquisition = acquisitions.save(acquisition);

        List<MatchResult> results = new ArrayList<>();
        for (int i = 0; i < current.size(); i++) {
            CrownGeometry crown = current.get(i);
            int j = assignment[i];
            boolean matched = j < known.size() && score[i][j] > 0;

            Tree tree;
            if (matched) {
                tree = known.get(j);
            } else {
                tree = new Tree();
                tree.setParcelId(parcelId);
                tree.setFirstSeen(date);
            }
            tree.setLastSeen(date);
            tree = trees.save(tree);

            TreeObservation observation = new TreeObservation();
            observation.setAcquisition(acquisition);
            observation.setCrownWkt(crown.polygon().toText());
            observation.setCentroidLongitude(crown.polygon().getCentroid().getX());
            observation.setCentroidLatitude(crown.polygon().getCentroid().getY());
            observation = observations.save(observation);

            TreeSnapshot snapshot = new TreeSnapshot();
            snapshot.setTree(tree);
            snapshot.setAcquisition(acquisition);
            snapshot.setObservation(observation);
            snapshot = snapshots.save(snapshot);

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
        return new TrackingResult(acquisition.getId(), results);
    }

    @Transactional(readOnly = true)
    public List<TreeSnapshot> history(String treeId) {
        if (!trees.existsById(treeId)) throw new TreeNotFoundException();
        return snapshots.findByTreeTreeIdOrderByAcquisitionAcquisitionDateDesc(treeId);
    }
}