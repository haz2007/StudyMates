import { ICS_ERROR_MESSAGES } from "@/lib/schedule";

import type { components } from "./schema";

type ErrorBody = components["schemas"]["ErrorResponse"];

/** An error answer from the API: `code` is stable, `message` is for developers. */
export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: unknown;

  constructor(
    status: number,
    code: string,
    message: string,
    details?: unknown,
  ) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

function isErrorBody(value: unknown): value is ErrorBody {
  return (
    typeof value === "object" &&
    value !== null &&
    "error" in value &&
    typeof (value as ErrorBody).error?.code === "string"
  );
}

type FetchResult<T> = { data?: T; error?: unknown; response: Response };

/** Returns the data of a successful answer, throws ApiError otherwise. */
export async function unwrap<T>(call: Promise<FetchResult<T>>): Promise<T> {
  const { data, error, response } = await call;
  if (response.ok) return data as T;
  if (isErrorBody(error)) {
    const { code, message, details } = error.error;
    throw new ApiError(response.status, code, message, details);
  }
  throw new ApiError(response.status, "http_error", response.statusText);
}

/** Names of the request fields the backend rejected (from a 422 answer). */
export function invalidFields(error: unknown): Set<string> {
  if (!(error instanceof ApiError) || !Array.isArray(error.details)) {
    return new Set();
  }
  const fields = (error.details as { loc?: unknown[] }[])
    .map((item) => item.loc?.at(-1))
    .filter((field): field is string => typeof field === "string");
  return new Set(fields);
}

const MESSAGES: Record<string, string> = {
  payment_screenshot_invalid: "Прикрепите изображение PNG, JPG или WebP.",
  payment_screenshot_too_large: "Скриншот должен быть не больше 5 МБ.",
  payment_report_pending: "По этому начислению уже ждёт подтверждения перевод.",
  payment_report_reviewed: "Репетитор уже обработал эту отметку об оплате.",
  telegram_not_linked: "Сначала привяжите Telegram в настройках уведомлений.",
  telegram_unavailable: "Бот StudyMates пока не настроен.",
  telegram_already_linked: "Telegram уже привязан. Обновите настройки.",
  charge_ineligible:
    "Начисление доступно для платного прошедшего занятия или поздней отмены.",
  payment_exceeds_balance:
    "Сумма превышает остаток к оплате. Проверьте текущий остаток.",
  payment_id_used: "Эта операция уже учтена. Проверьте список оплат.",
  homework_due_at: "Укажите срок в будущем.",
  homework_state: "Статус задания изменился. Обновите список.",
  homework_file_exists: "К этой записи уже прикреплён файл.",
  invalid_credentials: "Неверный email или пароль.",
  email_taken: "Этот email уже зарегистрирован. Попробуйте войти.",
  invalid_token:
    "Ссылка недействительна или уже использована. Запросите новую.",
  not_authenticated: "Войдите, чтобы продолжить.",
  invalid_refresh_token: "Сессия закончилась, войдите снова.",
  forbidden: "У вас нет прав на это действие.",
  role_required: "Для этого нужна другая роль. Добавьте её в профиле.",
  role_exists: "Эта роль у вас уже есть.",
  student_not_found: "Ученик не найден.",
  tutoring_not_found: "Связь с учеником не найдена.",
  guardian_link_not_found: "Связь с родителем не найдена.",
  guardian_link_revoked: "Доступ родителя уже отозван.",
  birth_date_locked:
    "Дату рождения нельзя изменить, пока к профилю привязаны родители.",
  already_linked: "Эта связь уже есть.",
  last_guardian:
    "Ребёнок без аккаунта не может остаться без родителя с полным доступом. Сначала пригласите другого.",
  invitation_not_found: "Приглашение не найдено. Проверьте ссылку.",
  invitation_used: "Это приглашение уже принято.",
  invitation_expired: "Срок действия приглашения истёк. Попросите новое.",
  invitation_revoked: "Приглашение отменено.",
  own_invitation: "Нельзя принять собственное приглашение.",
  validation_error: "Проверьте введённые данные.",
  schedule_source_not_found: "Источник расписания не найден.",
  place_not_found: "Место не найдено.",
  not_a_template: "Пары можно редактировать только у шаблона.",
  too_many_sources: "Можно подключить не больше 10 источников расписания.",
  too_many_places: "Можно добавить не больше 50 мест.",
  sync_too_often: "Календарь обновлялся меньше минуты назад. Попробуйте позже.",
  invalid_range: "Слишком большой период. Выберите не больше 100 дней.",
  slot_unavailable:
    "Это время уже не подходит: у кого-то из вас появились дела. Выберите другое.",
  slot_taken: "Это время только что заняли. Выберите другое.",
  lesson_in_past: "Записаться можно только на будущее время.",
  series_unavailable:
    "Ни одна из этих недель не свободна у обоих. Выберите другое время.",
  lesson_not_active: "Это занятие уже прошло или отменено.",
  lesson_not_requested: "Подтвердить можно только заявку.",
  ...ICS_ERROR_MESSAGES,
};

/** A message to show a person, in Russian. */
export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    return MESSAGES[error.code] ?? "Что-то пошло не так. Попробуйте ещё раз.";
  }
  return "Сервер недоступен. Проверьте соединение и попробуйте ещё раз.";
}
