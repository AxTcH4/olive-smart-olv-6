/** French display labels. Technical values stay unchanged in data and requests. */
import type {
  AnalysisStatus,
  MissionStatus,
  RiskStatus,
  RoleCode,
  TreeCondition,
  TreeStatus,
  UserStatus,
} from "@/types/domain";

export type Tone = "neutral" | "info" | "good" | "warn" | "bad" | "critical";
type Labels<T extends string> = Record<T, { label: string; tone: Tone }>;

export const analysisStatus: Labels<AnalysisStatus> = {
  PENDING: { label: "En attente", tone: "neutral" },
  RUNNING: { label: "En cours", tone: "info" },
  COMPLETED: { label: "Terminée", tone: "good" },
  FAILED: { label: "Échouée", tone: "bad" },
};

export const riskStatus: Labels<RiskStatus> = {
  LOW_RISK: { label: "Risque faible", tone: "good" },
  MODERATE_RISK: { label: "Risque modéré", tone: "warn" },
  HIGH_RISK: { label: "Risque élevé", tone: "bad" },
  INSPECTION_REQUIRED: { label: "Inspection requise", tone: "critical" },
};

export const treeCondition: Labels<TreeCondition> = {
  SAIN: { label: "Sain", tone: "good" },
  STRESSE: { label: "Stressé", tone: "warn" },
  MORT: { label: "Mort", tone: "critical" },
};

/** Visible state of a tree found by the live detection (visual indices, not a diagnosis). */
export const liveTreeState: Labels<"VIGOROUS" | "WATCH" | "WEAK" | "UNKNOWN" | "MISSING" | "PENDING"> = {
  VIGOROUS: { label: "Vigoureux", tone: "good" },
  WATCH: { label: "À surveiller", tone: "warn" },
  WEAK: { label: "Clairsemé", tone: "bad" },
  MISSING: { label: "Emplacement vide", tone: "critical" },
  UNKNOWN: { label: "Non évalué", tone: "neutral" },
  PENDING: { label: "En cours", tone: "info" },
};

export const treeStatus: Labels<TreeStatus> = {
  TRACKED: { label: "Suivi", tone: "good" },
  UNRESOLVED: { label: "Non résolu", tone: "warn" },
  INACTIVE: { label: "Inactif", tone: "neutral" },
};

export const missionStatus: Labels<MissionStatus> = {
  DRAFT: { label: "Brouillon", tone: "neutral" },
  PLANNED: { label: "Planifiée", tone: "info" },
  IN_PROGRESS: { label: "En cours", tone: "warn" },
  COMPLETED: { label: "Terminée", tone: "good" },
  CANCELLED: { label: "Annulée", tone: "bad" },
};

export const userStatus: Labels<UserStatus> = {
  ACTIVE: { label: "Actif", tone: "good" },
  DISABLED: { label: "Désactivé", tone: "bad" },
};

export const roleLabel: Record<RoleCode, string> = {
  USER: "Utilisateur",
  ADMIN: "Administrateur",
};

const date = new Intl.DateTimeFormat("fr-FR", { dateStyle: "medium" });
const dateTime = new Intl.DateTimeFormat("fr-FR", { dateStyle: "medium", timeStyle: "short" });
const number = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 2 });

const valid = (value: string) => !Number.isNaN(Date.parse(value));

export const formatDate = (value: string) => (valid(value) ? date.format(new Date(value)) : value);
export const formatDateTime = (value: string) =>
  valid(value) ? dateTime.format(new Date(value)) : value;
/** Scores and variations are shown raw: their scales are not specified. */
export const formatNumber = (value: number) => number.format(value);
export const shortId = (id: string) => (id.length > 13 ? `${id.slice(0, 4)}…${id.slice(-4)}` : id);
export const treeName = (id: string) => `Arbre ${shortId(id)}`;
