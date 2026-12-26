package ma.olivesmart.treetrackingservice.application.service;

import lombok.RequiredArgsConstructor;
import ma.olivesmart.treetrackingservice.domain.exception.InvalidParcelReferenceException;
import ma.olivesmart.treetrackingservice.domain.exception.ParcelNotFoundException;
import ma.olivesmart.treetrackingservice.domain.exception.TreeNotFoundException;
import ma.olivesmart.treetrackingservice.domain.model.Tree;
import ma.olivesmart.treetrackingservice.domain.model.TreeSnapshot;
import ma.olivesmart.treetrackingservice.infrastructure.repository.AcquisitionRepository;
import ma.olivesmart.treetrackingservice.infrastructure.repository.TreeRepository;
import ma.olivesmart.treetrackingservice.infrastructure.repository.TreeSnapshotRepository;
import ma.olivesmart.treetrackingservice.presentation.dto.ParcelSnapshotResponse;
import ma.olivesmart.treetrackingservice.presentation.dto.TreeResponse;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.List;
import java.util.UUID;
import java.util.regex.Pattern;

/** Read side of Table 29: GET /api/trees/{id}, GET /api/parcels/{id}/trees, GET /internal/parcels/{id}/snapshots. */
@Service
@RequiredArgsConstructor
public class TreeQueryService {

    private static final Pattern CANONICAL_UUID =
            Pattern.compile("^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$");

    private final TreeRepository trees;
    private final TreeSnapshotRepository snapshots;
    private final AcquisitionRepository acquisitions;

    @Transactional(readOnly = true)
    public TreeResponse getTree(String treeId) {
        return toResponse(trees.findById(treeId).orElseThrow(TreeNotFoundException::new));
    }

    /**
     * A parcel is referenced either by UUID (PDF 5.3) or by the legacy number used by POST /api/tracking/match; each is
     * looked up in its own column and nothing is converted. An unknown parcel gives an empty list (Table 29 lists no 404).
     */
    @Transactional(readOnly = true)
    public List<TreeResponse> treesOfParcel(String parcel) {
        List<Tree> found;
        if (CANONICAL_UUID.matcher(parcel).matches()) {
            found = trees.findByParcelRef(UUID.fromString(parcel));
        } else if (parcel.matches("\\d{1,18}")) {
            found = trees.findByParcelId(Long.parseLong(parcel));
        } else {
            throw new InvalidParcelReferenceException();
        }
        return found.stream().map(this::toResponse).toList();
    }

    /** 404 when no acquisition was ever registered for the parcel (what "unknown parcel" means is unspecified). */
    @Transactional(readOnly = true)
    public List<ParcelSnapshotResponse> snapshotsOfParcel(UUID parcelId) {
        if (!acquisitions.existsByParcelRef(parcelId)) throw new ParcelNotFoundException();
        return snapshots.findByAcquisitionParcelRefOrderByAcquisitionAcquisitionDateAsc(parcelId).stream()
                .map(s -> new ParcelSnapshotResponse(s.getExternalId(), UUID.fromString(s.getTree().getTreeId()),
                        s.getAcquisition().getExternalId(), s.getObservation().getExternalId(), s.getCreatedAt()))
                .toList();
    }

    private TreeResponse toResponse(Tree t) {
        TreeSnapshot latest = snapshots.findFirstByTreeTreeIdOrderByAcquisitionAcquisitionDateDesc(t.getTreeId()).orElse(null);
        Double lat = latest == null ? null : latest.getObservation().getCentroidLatitude();
        Double lon = latest == null ? null : latest.getObservation().getCentroidLongitude();
        return new TreeResponse(UUID.fromString(t.getTreeId()), t.getParcelRef(), lat, lon, null);
    }
}
