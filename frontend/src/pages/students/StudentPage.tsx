import { useStudent } from "@/api/students";
import { PageHeader } from "@/components/AppLayout";
import { InvitationsCard } from "@/components/InvitationsCard";
import { Loading, QueryError } from "@/components/states";
import { useCurrentUser } from "@/features/currentUser";

import { StudentOverview } from "./StudentOverview";

/** /app/student: the student's own profile. */
export function StudentPage() {
  const me = useCurrentUser();
  const { data, isPending, error, refetch } = useStudent(me.student?.id);

  return (
    <>
      <PageHeader
        title="Кабинет ученика"
        description="Ваши репетиторы и кто из родителей что видит."
      />
      {isPending ? (
        <Loading />
      ) : error ? (
        <QueryError error={error} onRetry={() => void refetch()} />
      ) : (
        <StudentOverview
          student={data}
          isSelf
          extraTabs={[
            {
              id: "invitations",
              label: "Приглашения",
              content: <InvitationsCard />,
            },
          ]}
        />
      )}
    </>
  );
}
