package ma.olivesmart.field_inspection_service.domains;

public final class MissionDefaults {
    /** ASSUMPTION (U2, approved): the PDF defines no creation status; creation is the "planning" step (Fig 23). */
    public static final MissionStatus INITIAL_STATUS = MissionStatus.PLANNED;

    private MissionDefaults() {}
}
