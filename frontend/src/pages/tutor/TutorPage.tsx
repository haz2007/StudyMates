import { PageHeader } from "@/components/AppLayout";
import { InvitationsCard } from "@/components/InvitationsCard";
import { LessonsCard } from "@/components/LessonsCard";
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
            id: "lessons",
            label: "Занятия",
            content: (
              <LessonsCard emptyHint="Занятий пока нет. Ученики записываются сами, а поставить занятие можно на странице ученика: вкладка «Репетиторы», кнопка «Поставить занятие»." />
            ),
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
