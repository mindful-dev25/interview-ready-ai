/** The backend's input limits (backend/app/core/limits.py), checked here first so nothing is sent just to be refused. */
export const MAX_RESUME_CHARS = 50_000;
export const MAX_JOB_TEXT_CHARS = 50_000;
export const MAX_REVIEWER_NOTES_CHARS = 2_000;
export const MAX_RESUME_FILE_MB = 5;

/** Text is trimmed before it is sent, so spaces around it do not count. */
export function isTooLong(text: string, limit: number) {
  return text.trim().length > limit;
}
