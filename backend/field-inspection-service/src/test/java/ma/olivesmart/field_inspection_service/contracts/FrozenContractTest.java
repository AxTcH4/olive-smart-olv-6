package ma.olivesmart.field_inspection_service.contracts;

import static org.assertj.core.api.Assertions.assertThat;

import ma.olivesmart.field_inspection_service.domains.*;
import ma.olivesmart.field_inspection_service.dtos.*;
import ma.olivesmart.field_inspection_service.entities.*;
import ma.olivesmart.field_inspection_service.integrations.*;
import ma.olivesmart.field_inspection_service.queries.ReferenceDataQuery;
import ma.olivesmart.field_inspection_service.repositories.*;
import ma.olivesmart.field_inspection_service.services.InspectionService;
import java.lang.reflect.Method;
import java.lang.reflect.RecordComponent;
import java.time.Instant;
import java.util.*;
import java.util.stream.Collectors;
import org.junit.jupiter.api.Test;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.JpaSpecificationExecutor;

/** Reflection check of shared contract v1 (plan section 12). */
class FrozenContractTest {

    private static String rec(Class<?> c) {
        return Arrays.stream(c.getRecordComponents()).map(RecordComponent::getName).collect(Collectors.joining(","));
    }

    private static Set<String> declared(Class<?> c) {
        return Arrays.stream(c.getDeclaredMethods()).filter(m -> java.lang.reflect.Modifier.isPublic(m.getModifiers()) && !m.isSynthetic())
                .map(m -> m.getReturnType().getSimpleName() + " " + m.getName() + Arrays.stream(m.getParameterTypes())
                        .map(Class::getSimpleName).collect(Collectors.joining(",", "(", ")")))
                .collect(Collectors.toCollection(TreeSet::new));
    }

    @Test void enums() {
        assertThat(TreeCondition.values()).extracting(Enum::name).containsExactly("SAIN", "STRESSE", "MORT");
        assertThat(MissionStatus.values()).extracting(Enum::name)
                .containsExactly("DRAFT", "PLANNED", "IN_PROGRESS", "COMPLETED", "CANCELLED");
        assertThat(MissionDefaults.INITIAL_STATUS).isEqualTo(MissionStatus.PLANNED);
    }

    @Test void dtos() {
        assertThat(rec(CreateInspectionRequest.class)).isEqualTo("missionId,treeId,riskAnalysisId,confirmedCondition,notes,photos");
        assertThat(rec(PhotoRequest.class)).isEqualTo("storageReference,capturedAt");
        assertThat(rec(InspectionResponse.class)).isEqualTo("id,missionId,treeId,riskAnalysisId,inspectorId,confirmedCondition,notes,inspectedAt,photos");
        assertThat(rec(PhotoResponse.class)).isEqualTo("id,storageReference,capturedAt");
        assertThat(rec(CreateMissionRequest.class)).isEqualTo("title,plannedAt");
        assertThat(rec(MissionResponse.class)).isEqualTo("id,title,status,plannedAt,createdBy");
        assertThat(rec(CandidateResponse.class)).isEqualTo("treeId,riskAnalysisId");
        assertThat(rec(ReferenceLabelResponse.class)).isEqualTo("inspectionId,treeId,riskAnalysisId,confirmedCondition,inspectedAt");
        assertThat(rec(ReferenceDataCriteria.class)).isEqualTo("treeId,confirmedCondition,from,to");
        assertThat(rec(RiskCandidate.class)).isEqualTo("treeId,riskAnalysisId");
    }

    @Test void entities() throws Exception {
        assertThat(TreeInspection.class.getDeclaredField("mission").getType()).isEqualTo(InspectionMission.class);
        assertThat(TreeInspection.class.getDeclaredField("photos").getName()).isEqualTo("photos");
        assertThat(InspectionPhoto.class.getDeclaredField("inspection").getType()).isEqualTo(TreeInspection.class);
        assertThat(InspectionMission.class.getMethod("create", String.class, Instant.class, MissionStatus.class, UUID.class)).isNotNull();
        assertThat(TreeInspection.class.getMethod("create", InspectionMission.class, UUID.class, UUID.class, UUID.class,
                TreeCondition.class, String.class, Instant.class)).isNotNull();
        assertThat(TreeInspection.class.getMethod("addPhoto", String.class, Instant.class).getReturnType()).isEqualTo(InspectionPhoto.class);
        // append-only: no public setter anywhere
        for (Class<?> c : List.of(InspectionMission.class, TreeInspection.class, InspectionPhoto.class)) {
            assertThat(Arrays.stream(c.getMethods()).map(Method::getName).filter(n -> n.startsWith("set"))).isEmpty();
        }
    }

    @Test void repositoriesAndQuery() throws Exception {
        assertThat(JpaRepository.class).isAssignableFrom(MissionRepository.class);
        assertThat(JpaRepository.class).isAssignableFrom(InspectionPhotoRepository.class);
        assertThat(JpaSpecificationExecutor.class).isAssignableFrom(InspectionRepository.class);
        assertThat(declared(MissionRepository.class)).isEmpty();
        assertThat(declared(InspectionPhotoRepository.class)).isEmpty();
        assertThat(declared(InspectionRepository.class)).containsExactly("List findByTreeIdOrderByInspectedAtDesc(UUID)");
        assertThat(declared(ReferenceDataQuery.class)).containsExactly("List findValidated(ReferenceDataCriteria)");
        assertThat(ReferenceDataQuery.class.getConstructor(InspectionRepository.class)).isNotNull();
    }

    @Test void serviceAndAdapters() {
        assertThat(declared(InspectionService.class)).containsExactlyInAnyOrder(
                "MissionResponse createMission(CreateMissionRequest,UUID)",
                "MissionResponse getMission(UUID)",
                "InspectionResponse createInspection(CreateInspectionRequest,UUID)",
                "List getTreeInspections(UUID)",
                "List getCandidates()",
                "List getReferenceLabels(ReferenceDataCriteria)");
        assertThat(declared(TreeTrackingClient.class)).containsExactly("boolean exists(UUID)");
        assertThat(declared(RiskCandidatesClient.class)).containsExactly("List listCandidates()");
    }
}
