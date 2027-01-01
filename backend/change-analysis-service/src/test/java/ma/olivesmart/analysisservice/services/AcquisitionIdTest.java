package ma.olivesmart.analysisservice.services;

import ma.olivesmart.analysisservice.integrations.dto.AcquisitionCandidate;
import org.junit.jupiter.api.Test;

import java.time.LocalDate;
import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;

class AcquisitionIdTest {

    private final AcquisitionCandidate image =
            new AcquisitionCandidate("local-archive", "oqds-wv2-2019", LocalDate.of(2019, 6, 15), "image.tif");

    @Test
    void meme_image_et_meme_parcelle_donnent_le_meme_identifiant() {
        UUID parcel = UUID.randomUUID();
        assertThat(AnalysisOrchestrator.acquisitionId(image, parcel)).isEqualTo(AnalysisOrchestrator.acquisitionId(image, parcel));
    }

    @Test
    void deux_parcelles_sur_la_meme_image_ont_des_acquisitions_distinctes() {
        assertThat(AnalysisOrchestrator.acquisitionId(image, UUID.randomUUID()))
                .isNotEqualTo(AnalysisOrchestrator.acquisitionId(image, UUID.randomUUID()));
    }
}
