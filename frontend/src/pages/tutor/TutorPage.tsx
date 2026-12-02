import { PageHeader } from "@/components/AppLayout";
import { InvitationsCard } from "@/components/InvitationsCard";
import { useCurrentUser } from "@/features/currentUser";

import { InviteStudentCard } from "./InviteStudentCard";
import { TutorStudentsCard } from "./TutorStudentsCard";

export function TutorPage() {
  const me = useCurrentUser();
  const subjects = me.tutor?.subjects ?? [];

  return (
    <>
      <PageHeader
        title="Кабинет репетитора"
        description="Ваши ученики и условия занятий с ними."
      />
      <TutorStudentsCard subjects={subjects} />
      <InviteStudentCard subjects={subjects} />
      <InvitationsCard />
    </>
  );
}
