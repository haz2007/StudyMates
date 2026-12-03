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
export type TemplateIn = Schemas["TemplateIn"];
export type TemplateEntryIn = Schemas["TemplateEntryIn"];
export type BreakIn = Schemas["BreakIn"];
export type TemplateSourceCreate = Schemas["TemplateSourceCreate"];
export type IcsSourceCreate = Schemas["IcsSourceCreate"];
export type SourceUpdate = Schemas["SourceUpdate"];
export type WeekParity = Schemas["WeekParity"];
export type SyncChanges = Schemas["SyncChanges"];
