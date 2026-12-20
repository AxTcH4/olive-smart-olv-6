"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { UserPlus } from "lucide-react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import type { ReactNode } from "react";
import { useForm } from "react-hook-form";
import { toast } from "sonner";
import {
  ContractNotice,
  DataTable,
  Details,
  EmptyState,
  Field,
  linkClass,
  PageHeader,
  QueryView,
  StatusBadge,
} from "@/components/common";
import { useSession } from "@/components/layout/session";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { useQuery } from "@/hooks/use-query";
import { api } from "@/lib/api";
import { errorMessage } from "@/lib/api/errors";
import { formatDateTime, roleLabel, userStatus } from "@/lib/labels";
import { rolesSchema, userSchema, userUpdateSchema } from "@/lib/validation";
import { ROLE_CODES, USER_STATUSES, type User } from "@/types/domain";

const LIST = "/administration/utilisateurs";

function AdminOnly({ children }: { children: ReactNode }) {
  const { isAdmin } = useSession();
  return isAdmin ? children : <EmptyState title="Accès réservé au rôle ADMIN" />;
}

function UserSummary({ user }: { user: User }) {
  return (
    <Details
      items={[
        ["Prénom", user.firstName],
        ["Nom", user.lastName],
        ["Adresse électronique", user.email],
        ["Rôles", user.roles.map((r) => roleLabel[r]).join(", ")],
        ["Statut", <StatusBadge key="s" labels={userStatus} value={user.status} />],
        ["Créé le", formatDateTime(user.createdAt)],
      ]}
    />
  );
}

export function ProfilePage() {
  const profile = useQuery("profile", () => api.users.me());
  return (
    <>
      <PageHeader title="Profil" description="Vos informations de compte." />
      <QueryView query={profile}>
        {(user) => (
          <Card>
            <CardContent>
              <UserSummary user={user} />
            </CardContent>
          </Card>
        )}
      </QueryView>
    </>
  );
}

function Users() {
  const users = useQuery("users", () => api.users.list());
  return (
    <>
      <PageHeader
        title="Administration des utilisateurs"
        description="Comptes et rôles."
        actions={
          <Button asChild>
            <Link href={`${LIST}/nouveau`}>
              <UserPlus /> Créer un utilisateur
            </Link>
          </Button>
        }
      />
      <QueryView query={users} empty="Aucun utilisateur">
        {(list) => (
          <DataTable head={["Nom", "Adresse électronique", "Rôles", "Statut"]}>
            {list.map((u) => (
              <tr key={u.id}>
                <td>
                  <Link className={linkClass} href={`${LIST}/${u.id}`}>
                    {u.firstName} {u.lastName}
                  </Link>
                </td>
                <td>{u.email}</td>
                <td>{u.roles.map((r) => roleLabel[r]).join(", ")}</td>
                <td>
                  <StatusBadge labels={userStatus} value={u.status} />
                </td>
              </tr>
            ))}
          </DataTable>
        )}
      </QueryView>
    </>
  );
}

export const UsersPage = () => (
  <AdminOnly>
    <Users />
  </AdminOnly>
);

function RoleCheckboxes({ register }: { register: () => object }) {
  return (
    <div className="flex gap-4">
      {ROLE_CODES.map((role) => (
        <label key={role} className="flex items-center gap-2 text-sm">
          <input type="checkbox" value={role} className="size-4 accent-primary" {...register()} />
          {roleLabel[role]}
        </label>
      ))}
    </div>
  );
}

function CreateUser() {
  const router = useRouter();
  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isSubmitting },
  } = useForm({
    resolver: zodResolver(userSchema),
    defaultValues: { email: "", firstName: "", lastName: "", roles: ["USER" as const] },
  });

  const submit = handleSubmit(async (values) => {
    try {
      await api.users.create(values);
      toast.success("Utilisateur créé.");
      reset();
      router.push(LIST);
    } catch (error) {
      toast.error(errorMessage(error));
    }
  });

  return (
    <>
      <PageHeader title="Créer un utilisateur" back={{ href: LIST, label: "Utilisateurs" }} />
      {!api.supports.userWrite && (
        <ContractNotice>Le corps de la requête POST /api/users n’est pas documenté.</ContractNotice>
      )}
      <form onSubmit={submit} noValidate className="mt-4 max-w-md space-y-4">
        <Field label="Prénom" error={errors.firstName?.message}>
          <Input {...register("firstName")} />
        </Field>
        <Field label="Nom" error={errors.lastName?.message}>
          <Input {...register("lastName")} />
        </Field>
        <Field label="Adresse électronique" error={errors.email?.message}>
          <Input type="email" {...register("email")} />
        </Field>
        <fieldset className="space-y-2">
          <legend className="text-sm font-medium">Rôles</legend>
          <RoleCheckboxes register={() => register("roles")} />
          {errors.roles && (
            <p role="alert" className="text-sm text-destructive">
              {errors.roles.message}
            </p>
          )}
        </fieldset>
        <Button type="submit" disabled={isSubmitting || !api.supports.userWrite}>
          Créer
        </Button>
      </form>
    </>
  );
}

export const UserCreatePage = () => (
  <AdminOnly>
    <CreateUser />
  </AdminOnly>
);

function EditForms({ user, onSaved }: { user: User; onSaved: () => void }) {
  const session = useSession();
  const profile = useForm({ resolver: zodResolver(userUpdateSchema), defaultValues: user });
  const roles = useForm({ resolver: zodResolver(rolesSchema), defaultValues: { roles: user.roles } });

  async function run(action: () => Promise<unknown>, message: string) {
    try {
      await action();
      toast.success(message);
      if (user.id === session.user?.id) session.refresh();
      else onSaved();
    } catch (error) {
      toast.error(errorMessage(error));
    }
  }

  return (
    <div className="mt-4 grid gap-4 md:grid-cols-2">
      <Card>
        <CardHeader>
          <CardTitle>Profil et statut</CardTitle>
        </CardHeader>
        <CardContent>
          <form
            noValidate
            className="space-y-4"
            onSubmit={profile.handleSubmit((values) =>
              run(() => api.users.update(user.id, values), "Profil mis à jour."),
            )}
          >
            <Field label="Prénom" error={profile.formState.errors.firstName?.message}>
              <Input {...profile.register("firstName")} />
            </Field>
            <Field label="Nom" error={profile.formState.errors.lastName?.message}>
              <Input {...profile.register("lastName")} />
            </Field>
            <Field label="Statut">
              <NativeSelect {...profile.register("status")}>
                {USER_STATUSES.map((s) => (
                  <NativeSelectOption key={s} value={s}>
                    {userStatus[s].label}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
            <Button type="submit" disabled={!api.supports.userWrite || profile.formState.isSubmitting}>
              Enregistrer
            </Button>
          </form>
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>Rôles</CardTitle>
        </CardHeader>
        <CardContent>
          <form
            noValidate
            className="space-y-4"
            onSubmit={roles.handleSubmit((values) =>
              run(() => api.users.replaceRoles(user.id, values.roles), "Rôles remplacés."),
            )}
          >
            <RoleCheckboxes register={() => roles.register("roles")} />
            {roles.formState.errors.roles && (
              <p role="alert" className="text-sm text-destructive">
                {roles.formState.errors.roles.message}
              </p>
            )}
            <Button type="submit" disabled={!api.supports.userWrite || roles.formState.isSubmitting}>
              Remplacer les rôles
            </Button>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}

function UserDetail() {
  const { userId } = useParams<{ userId: string }>();
  const user = useQuery(`user:${userId}`, () => api.users.get(userId));
  return (
    <>
      <PageHeader title="Utilisateur" back={{ href: LIST, label: "Utilisateurs" }} />
      <QueryView query={user}>
        {(u) => (
          <>
            <Card>
              <CardContent>
                <UserSummary user={u} />
              </CardContent>
            </Card>
            {!api.supports.userWrite && (
              <div className="mt-4">
                <ContractNotice>
                  Les corps de PATCH et PUT sur /api/users ne sont pas documentés.
                </ContractNotice>
              </div>
            )}
            <EditForms key={u.updatedAt} user={u} onSaved={user.reload} />
          </>
        )}
      </QueryView>
    </>
  );
}

export const UserDetailPage = () => (
  <AdminOnly>
    <UserDetail />
  </AdminOnly>
);
