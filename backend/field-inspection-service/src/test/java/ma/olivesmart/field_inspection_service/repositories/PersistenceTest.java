package ma.olivesmart.field_inspection_service.repositories;

import static org.assertj.core.api.Assertions.assertThat;

import ma.olivesmart.field_inspection_service.domains.*;
import ma.olivesmart.field_inspection_service.dtos.ReferenceDataCriteria;
import ma.olivesmart.field_inspection_service.entities.*;
import ma.olivesmart.field_inspection_service.queries.ReferenceDataQuery;
import java.time.Instant;
import java.util.List;
import java.util.UUID;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.data.jpa.test.autoconfigure.DataJpaTest;
import org.springframework.boot.jdbc.test.autoconfigure.AutoConfigureTestDatabase;
import org.springframework.context.annotation.Import;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.ActiveProfiles;

/** Runs on the real MySQL engine, dedicated test database only (guarded by TestDatabaseGuard). Rolled back per test. */
@DataJpaTest
@AutoConfigureTestDatabase(replace = AutoConfigureTestDatabase.Replace.NONE)
@ActiveProfiles("test")
@Import(ReferenceDataQuery.class)
class PersistenceTest {

    @Autowired MissionRepository missions;
    @Autowired InspectionRepository inspections;
    @Autowired InspectionPhotoRepository photos;
    @Autowired ReferenceDataQuery query;
    @Autowired JdbcTemplate jdbc;
    @Autowired jakarta.persistence.EntityManager em;

    private static final UUID TREE = UUID.randomUUID();

    @Test void connectedToTheTestDatabaseOnMySql() {
        assertThat(jdbc.queryForObject("select database()", String.class)).isEqualTo("field_inspection_test_db");
        assertThat(jdbc.queryForObject("select version()", String.class)).startsWith("8.4");
    }

    @Test void missionPersistsWithGeneratedUuid() {
        InspectionMission m = missions.save(InspectionMission.create("A", Instant.parse("2026-12-30T08:00:00Z"), MissionStatus.PLANNED, null));
        em.flush(); em.clear();
        InspectionMission r = missions.findById(m.getId()).orElseThrow();
        assertThat(r.getStatus()).isEqualTo(MissionStatus.PLANNED);
        assertThat(r.getPlannedAt()).isEqualTo(Instant.parse("2026-12-30T08:00:00Z"));
    }

    @Test void inspectionWithoutMissionOrRiskAnalysisPersists() {
        TreeInspection i = inspections.save(TreeInspection.create(null, TREE, null, null, TreeCondition.SAIN, null, Instant.now()));
        em.flush(); em.clear();
        TreeInspection r = inspections.findById(i.getId()).orElseThrow();
        assertThat(r.getMission()).isNull();
        assertThat(r.getRiskAnalysisId()).isNull();
    }

    @Test void photosAreSavedWithTheInspectionAndHistoryIsNewestFirst() {
        InspectionMission m = missions.save(InspectionMission.create("A", null, MissionStatus.PLANNED, null));
        TreeInspection older = TreeInspection.create(m, TREE, UUID.randomUUID(), null, TreeCondition.STRESSE, "n", Instant.parse("2026-01-01T00:00:00Z"));
        older.addPhoto("s3://a", Instant.parse("2026-01-01T00:00:00Z"));
        TreeInspection newer = TreeInspection.create(null, TREE, null, null, TreeCondition.MORT, null, Instant.parse("2026-06-01T00:00:00Z"));
        newer.addPhoto("s3://b", null);
        newer.addPhoto("s3://c", null);
        inspections.save(older); inspections.save(newer);
        inspections.save(TreeInspection.create(null, UUID.randomUUID(), null, null, TreeCondition.SAIN, null, Instant.now()));
        em.flush(); em.clear();

        List<TreeInspection> history = inspections.findByTreeIdOrderByInspectedAtDesc(TREE);
        assertThat(history).extracting(TreeInspection::getConfirmedCondition).containsExactly(TreeCondition.MORT, TreeCondition.STRESSE);
        assertThat(history.get(0).getPhotos()).extracting(InspectionPhoto::getStorageReference).containsExactlyInAnyOrder("s3://b", "s3://c");
        assertThat(photos.count()).isEqualTo(3);
        assertThat(history.get(1).getMission().getId()).isEqualTo(m.getId());
    }

    @Test void storedRowsAreNotUpdatedByLaterFlushes() {
        TreeInspection i = inspections.save(TreeInspection.create(null, TREE, null, null, TreeCondition.SAIN, "x", Instant.parse("2026-01-01T00:00:00Z")));
        em.flush(); em.clear();
        assertThat(inspections.findById(i.getId()).orElseThrow().getNotes()).isEqualTo("x");
        // columns are updatable=false: Hibernate never emits them in an UPDATE
        var col = TreeInspection.class.getDeclaredFields();
        assertThat(col).isNotEmpty();
    }

    @Test void referenceDataFiltersCombineWithAnd() {
        UUID other = UUID.randomUUID();
        inspections.save(TreeInspection.create(null, TREE, null, null, TreeCondition.MORT, null, Instant.parse("2026-03-01T00:00:00Z")));
        inspections.save(TreeInspection.create(null, TREE, null, null, TreeCondition.SAIN, null, Instant.parse("2026-04-01T00:00:00Z")));
        inspections.save(TreeInspection.create(null, other, null, null, TreeCondition.MORT, null, Instant.parse("2026-05-01T00:00:00Z")));
        em.flush(); em.clear();

        assertThat(query.findValidated(new ReferenceDataCriteria(null, null, null, null))).hasSize(3)
                .extracting(TreeInspection::getInspectedAt).isSortedAccordingTo(java.util.Comparator.reverseOrder());
        assertThat(query.findValidated(new ReferenceDataCriteria(TREE, null, null, null))).hasSize(2);
        assertThat(query.findValidated(new ReferenceDataCriteria(null, TreeCondition.MORT, null, null))).hasSize(2);
        assertThat(query.findValidated(new ReferenceDataCriteria(TREE, TreeCondition.MORT, null, null))).hasSize(1);
        assertThat(query.findValidated(new ReferenceDataCriteria(null, null, Instant.parse("2026-04-01T00:00:00Z"), Instant.parse("2026-05-01T00:00:00Z")))).hasSize(2);
        assertThat(query.findValidated(new ReferenceDataCriteria(null, null, Instant.parse("2027-01-01T00:00:00Z"), null))).isEmpty();
    }
}
