package ma.olivesmart.treetrackingservice.presentation.controller;

import lombok.RequiredArgsConstructor;
import ma.olivesmart.contract.ApiResponse;
import ma.olivesmart.treetrackingservice.application.service.TreeQueryService;
import ma.olivesmart.treetrackingservice.presentation.dto.TreeResponse;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.List;

/** Table 29 public reads. 401/403 are not produced here: Tree Tracking has no security layer yet. */
@RestController
@RequestMapping("/api")
@RequiredArgsConstructor
public class TreeController {

    private final TreeQueryService service;

    @GetMapping("/trees/{treeId}")
    public ResponseEntity<ApiResponse<TreeResponse>> tree(@PathVariable String treeId) {
        return ResponseEntity.ok(ApiResponse.success("Tree retrieved successfully", service.getTree(treeId)));
    }

    @GetMapping("/parcels/{parcelId}/trees")
    public ResponseEntity<ApiResponse<List<TreeResponse>>> parcelTrees(@PathVariable String parcelId) {
        return ResponseEntity.ok(ApiResponse.success("Trees retrieved successfully", service.treesOfParcel(parcelId)));
    }
}
