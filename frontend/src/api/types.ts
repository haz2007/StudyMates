import type { components } from "./schema";

type Schemas = components["schemas"];

export type Me = Schemas["MeResponse"];
export type Role = Schemas["Role"];
export type Action = Schemas["Action"];
export type LessonFormat = Schemas["LessonFormat"];
export type GuardianPermissions = Schemas["GuardianPermissions"];
export type StudentDetail = Schemas["StudentDetail"];
export type TutoringOut = Schemas["TutoringOut"];
export type GuardianOut = Schemas["GuardianOut"];
export type ChildItem = Schemas["ChildItem"];
export type TutorStudentItem = Schemas["TutorStudentItem"];
export type InvitationOut = Schemas["InvitationOut"];
export type LessonOut = Schemas["LessonOut"];
export type SeriesOut = Schemas["SeriesOut"];
export type InvitationPreview = Schemas["InvitationPreview"];
export type InvitationCreated = Schemas["InvitationCreated"];
export type StudentTerms = Schemas["StudentTerms"];
export type RegisterRequest = Schemas["RegisterRequest"];
export type UpdateMeRequest = Schemas["UpdateMeRequest"];
export type UpdateTutoringRequest = Schemas["UpdateTutoringRequest"];
export type StudentInvitationCreate = Schemas["StudentInvitationCreate"];
export type GuardianInvitationCreate = Schemas["GuardianInvitationCreate"];

export const ALL_PERMISSIONS: GuardianPermissions = {
  schedule: true,
  homework: true,
  finance: true,
  feedback: true,
};

export type CalendarOut = Schemas["CalendarOut"];
export type SourceOut = Schemas["SourceOut"];
export type PlaceOut = Schemas["PlaceOut"];
export type BusyBlockOut = Schemas["BusyBlockOut"];
export type BusyBlockIn = Schemas["BusyBlockIn"];
export type TemplateIn = Schemas["TemplateIn"];
export type TemplateEntryIn = Schemas["TemplateEntryIn"];
export type BreakIn = Schemas["BreakIn"];
export type TemplateSourceCreate = Schemas["TemplateSourceCreate"];
export type IcsSourceCreate = Schemas["IcsSourceCreate"];
export type SourceUpdate = Schemas["SourceUpdate"];
export type WeekParity = Schemas["WeekParity"];
export type SyncChanges = Schemas["SyncChanges"];

export type RuleIn = CalendarOut["rules"][number];
export type RuleKind = RuleIn["kind"];
export type AvailabilityRequest = Schemas["AvailabilityRequest"];
export type AvailabilityOut = Schemas["AvailabilityOut"];
export type ZoneOut = Schemas["ZoneOut"];
export type ReasonOut = Schemas["ReasonOut"];
export type SlotOut = Schemas["SlotOut"];
export type VerdictOut = Schemas["VerdictOut"];
export type ZoneKind = Schemas["ZoneKind"];
export type ClassFilter = Schemas["ClassFilter"];
