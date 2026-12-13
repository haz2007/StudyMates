export function lessonPanelSearch(
  search: URLSearchParams,
  lessonId: string,
): string {
  const next = new URLSearchParams(search);
  next.set("lesson", lessonId);
  return `?${next.toString()}`;
}
