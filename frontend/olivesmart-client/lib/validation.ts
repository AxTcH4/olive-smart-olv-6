import { z } from "zod";
import { ROLE_CODES, TREE_CONDITIONS, USER_STATUSES } from "@/types/domain";

const uuid = (label: string) => z.guid({ error: `${label} : identifiant UUID requis.` });
const text = (label: string) => z.string().trim().min(1, `${label} est obligatoire.`);

export const loginSchema = z.object({
  email: z.email("Adresse électronique invalide."),
  password: text("Le mot de passe"),
});

export const analysisSchema = z
  .object({
    parcelId: uuid("Parcelle"),
    dateFrom: z.iso.date("La date de début est obligatoire."),
    dateTo: z.iso.date("La date de fin est obligatoire."),
  })
  .refine((v) => v.dateFrom <= v.dateTo, {
    path: ["dateTo"],
    message: "La date de fin doit être postérieure ou égale à la date de début.",
  });

const position = z.tuple([z.number().min(-180).max(180), z.number().min(-90).max(90)]);

export const polygonSchema = z.object(
  {
    type: z.literal("Polygon"),
    coordinates: z
      .array(
        z
          .array(position)
          .min(4, "Le contour doit comporter au moins trois sommets.")
          .refine((ring) => {
            const [first, last] = [ring[0], ring[ring.length - 1]];
            return !!first && first[0] === last[0] && first[1] === last[1];
          }, "Le contour doit être fermé."),
      )
      .min(1),
  },
  { error: "Dessinez le contour de la parcelle sur la carte." },
);

export const parcelSchema = z.object({
  name: text("Le nom de la parcelle"),
  geometry: polygonSchema,
});

export const userSchema = z.object({
  email: z.email("Adresse électronique invalide."),
  firstName: text("Le prénom"),
  lastName: text("Le nom"),
  roles: z.array(z.enum(ROLE_CODES)).min(1, "Sélectionnez au moins un rôle."),
});

export const userUpdateSchema = z.object({
  firstName: text("Le prénom"),
  lastName: text("Le nom"),
  status: z.enum(USER_STATUSES),
});

export const rolesSchema = userSchema.pick({ roles: true });

export const missionSchema = z.object({
  title: text("Le titre"),
  plannedAt: text("La date prévue"),
});

export const inspectionSchema = z.object({
  missionId: uuid("Mission d’inspection"),
  treeId: uuid("Arbre"),
  riskAnalysisId: uuid("Analyse de risque"),
  confirmedCondition: z.enum(TREE_CONDITIONS, { error: "Sélectionnez l’état sanitaire constaté." }),
  notes: z.string(),
});

export const isUuid = (value: string) => z.guid().safeParse(value).success;
