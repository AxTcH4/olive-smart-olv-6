package ma.olivesmart.userservice.presentation.controller;


import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import ma.olivesmart.contract.ApiResponse;
import ma.olivesmart.userservice.application.service.ParcelService;
import ma.olivesmart.userservice.domain.model.Parcel;
import ma.olivesmart.userservice.presentation.dto.ParcelRequest;
import ma.olivesmart.userservice.presentation.dto.ParcelResponse;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.web.bind.annotation.*;

import java.util.List;

@RestController
@RequestMapping("/api/parcels")
@RequiredArgsConstructor
public class ParcelController {

    private final ParcelService parcelService;

    @PostMapping
    public ResponseEntity<ApiResponse<ParcelResponse>> create(@AuthenticationPrincipal Jwt jwt,
                                                              @Valid @RequestBody ParcelRequest request) {
        Parcel parcel = parcelService.create(userId(jwt), java.util.UUID.fromString(jwt.getSubject()), request.name(), request.description(),
                request.geometry().coordinates());
        return ResponseEntity.status(HttpStatus.CREATED)
                .body(ApiResponse.success("Parcel created successfully", ParcelResponse.from(parcel)));
    }

    @GetMapping
    public ResponseEntity<ApiResponse<List<ParcelResponse>>> list(@AuthenticationPrincipal Jwt jwt) {
        List<ParcelResponse> parcels = parcelService.list(userId(jwt), isAdmin(jwt)).stream()
                .map(ParcelResponse::from).toList();
        return ResponseEntity.ok(ApiResponse.success("Parcels retrieved successfully", parcels));
    }

    @GetMapping("/{id}")
    public ResponseEntity<ApiResponse<ParcelResponse>> get(@AuthenticationPrincipal Jwt jwt,
                                                           @PathVariable java.util.UUID id) {
        Parcel parcel = parcelService.get(id, userId(jwt), isAdmin(jwt));
        return ResponseEntity.ok(ApiResponse.success("Parcel retrieved successfully", ParcelResponse.from(parcel)));
    }

    @PutMapping("/{id}")
    public ResponseEntity<ApiResponse<ParcelResponse>> update(@AuthenticationPrincipal Jwt jwt,
                                                              @PathVariable java.util.UUID id,
                                                              @Valid @RequestBody ParcelRequest request) {
        Parcel parcel = parcelService.update(id, userId(jwt), isAdmin(jwt), request.name(),
                request.description(), request.geometry().coordinates());
        return ResponseEntity.ok(ApiResponse.success("Parcel updated successfully", ParcelResponse.from(parcel)));
    }

    @DeleteMapping("/{id}")
    public ResponseEntity<Void> delete(@AuthenticationPrincipal Jwt jwt, @PathVariable java.util.UUID id) {
        parcelService.delete(id, userId(jwt), isAdmin(jwt));
        return ResponseEntity.noContent().build();
    }

    private static Long userId(Jwt jwt) {
        return ((Number) jwt.getClaim("uid")).longValue();
    }

    private static boolean isAdmin(Jwt jwt) {
        List<String> roles = jwt.getClaimAsStringList("roles");
        return roles != null && roles.contains("ADMIN");
    }
}
