import { PageHeader } from "@/components/AppLayout";
import { InvitationsCard } from "@/components/InvitationsCard";
import { Tabs } from "@/components/ui/tabs";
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
      <Tabs
        label="Кабинет репетитора"
        tabs={[
          {
            id: "students",
            label: "Ученики",
            content: <TutorStudentsCard subjects={subjects} />,
          },
          {
            id: "invite",
            label: "Пригласить ученика",
            content: <InviteStudentCard subjects={subjects} />,
          },
          {
            id: "invitations",
            label: "Приглашения",
            content: <InvitationsCard />,
          },
        ]}
      />
    </>
  );
}
