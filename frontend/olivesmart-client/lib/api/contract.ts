/**
 * Operations used by the UI. Both the Gateway adapter and the mock adapter
 * implement this interface, so switching mode never touches components.
 *
 * `*Draft` types are UI form values, NOT wire formats: no request body is
 * documented for those operations, so only the mock adapter accepts them.
 */
import type {
  AnalysisJobResponse,
  ChangeIndicatorsDTO,
  CreateAnalysisJobRequest,
  CreateInspectionRequest,
  InspectionCandidate,
  InspectionMission,
  InspectionPhotoInput,
  Parcel,
  PolygonGeometry,
  RiskAssessmentResponse,
  RoleCode,
  Tree,
  TreeInspection,
  TreeSnapshot,
  User,
  UserStatus,
} from "@/types/domain";

export interface UserDraft {
  email: string;
  firstName: string;
  lastName: string;
  roles: RoleCode[];
}

export interface UserUpdateDraft {
  firstName: string;
  lastName: string;
  status: UserStatus;
}

export interface ParcelDraft {
  name: string;
  geometry: PolygonGeometry;
}

/** Result of uploading a drone image: its footprint becomes the parcel geometry. */
export interface UploadedImagery {
  imageId: string;
  acquisitionDate: string;
  footprint: PolygonGeometry;
  gsdM: number;
  georeferencing: "GEOTIFF" | "EXIF_GPS";
}

export interface MissionDraft {
  title: string;
  plannedAt: string;
}

/** Which operations lack a documented contract in real mode. */
export interface Capabilities {
  login: boolean;
  userWrite: boolean;
  parcels: boolean;
  missionList: boolean;
  missionCreate: boolean;
  photoUpload: boolean;
}

export interface OliveSmartApi {
  supports: Capabilities;
  auth: {
    login(email: string, password: string): Promise<void>;
    logout(): Promise<void>;
  };
  users: {
    me(): Promise<User>;
    list(): Promise<User[]>;
    get(userId: string): Promise<User>;
    create(draft: UserDraft): Promise<User>;
    update(userId: string, draft: UserUpdateDraft): Promise<User>;
    replaceRoles(userId: string, roles: RoleCode[]): Promise<User>;
  };
  parcels: {
    list(): Promise<Parcel[]>;
    get(parcelId: string): Promise<Parcel>;
    create(draft: ParcelDraft): Promise<Parcel>;
    update(parcelId: string, draft: ParcelDraft): Promise<Parcel>;
  };
  imagery: {
    upload(file: File, acquisitionDate: string, gsdCm?: number): Promise<UploadedImagery>;
  };
  analyses: {
    create(body: CreateAnalysisJobRequest): Promise<AnalysisJobResponse>;
    list(): Promise<AnalysisJobResponse[]>;
    get(jobId: string): Promise<AnalysisJobResponse>;
    results(jobId: string): Promise<ChangeIndicatorsDTO[]>;
  };
  trees: {
    listByParcel(parcelId: string): Promise<Tree[]>;
    get(treeId: string): Promise<Tree>;
    snapshots(treeId: string): Promise<TreeSnapshot[]>;
  };
  risks: {
    byTree(treeId: string): Promise<RiskAssessmentResponse[]>;
    byParcel(parcelId: string): Promise<RiskAssessmentResponse[]>;
  };
  inspections: {
    candidates(): Promise<InspectionCandidate[]>;
    create(body: CreateInspectionRequest): Promise<{ inspectionId: string }>;
    byTree(treeId: string): Promise<TreeInspection[]>;
    referenceData(): Promise<TreeInspection[]>;
  };
  missions: {
    list(): Promise<InspectionMission[]>;
    get(missionId: string): Promise<InspectionMission>;
    create(draft: MissionDraft): Promise<InspectionMission>;
  };
  photos: {
    upload(file: File): Promise<InspectionPhotoInput>;
  };
}
