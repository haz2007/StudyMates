import { CalendarDays } from "lucide-react";
import { Link } from "react-router";

import type { StudentDetail } from "@/api/types";
import { Button } from "@/components/ui/button";
import { allows } from "@/lib/permissions";

import { EditStudentCard } from "./EditStudentCard";
import { GuardiansCard } from "./GuardiansCard";
import { InviteGuardianCard } from "./InviteGuardianCard";
import { TutoringsCard } from "./TutoringsCard";

/**
 * One student as the current user sees them. What is shown and which buttons appear
 * follows `allowed_actions` from the API, so the rules live only on the backend.
 */
export function StudentOverview({
  student,
  isSelf,
}: {
  student: StudentDetail;
  isSelf: boolean;
}) {
  const can = (action: StudentDetail["allowed_actions"][number]) =>
    allows(student.allowed_actions, action);
  const showGuardians =
    isSelf || student.guardians.length > 0 || can("student.manage_guardians");

  return (
    <>
      {can("student.schedule") ? (
        <Button asChild variant="outline" className="self-start">
          <Link
            to={
              isSelf ? "/app/schedule" : `/app/students/${student.id}/schedule`
            }
          >
            <CalendarDays aria-hidden="true" />
            {isSelf ? "Моё расписание" : "Расписание ученика"}
          </Link>
        </Button>
      ) : null}
      <TutoringsCard student={student} isSelf={isSelf} />
      {showGuardians ? (
        <GuardiansCard student={student} isSelf={isSelf} />
      ) : null}
      {can("student.invite_guardian") ? (
        <InviteGuardianCard student={student} isSelf={isSelf} />
      ) : null}
      {can("student.edit") && !student.has_account ? (
        <EditStudentCard student={student} />
      ) : null}
    </>
  );
}
