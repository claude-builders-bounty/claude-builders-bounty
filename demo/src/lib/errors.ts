// User-facing errors carry a code + a message for the user, never a stack
// trace or SQL error (CLAUDE.md §6 rule 4).
export type ErrorCode =
  | "NOT_FOUND"
  | "VALIDATION_FAILED"
  | "UNAUTHORIZED"
  | "INTERNAL";

export class AppError extends Error {
  readonly code: ErrorCode;
  readonly status: number;

  constructor(code: ErrorCode, status: number, message: string) {
    super(message);
    this.code = code;
    this.status = status;
  }
}

export function toErrorResponse(err: unknown): Response {
  if (err instanceof AppError) {
    return Response.json(
      { code: err.code, message: err.message },
      { status: err.status },
    );
  }
  return Response.json(
    { code: "INTERNAL", message: "Something went wrong. Try again." },
    { status: 500 },
  );
}
