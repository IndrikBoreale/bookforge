"""Fehler mit Message-Keys, damit die Oberfläche sie in DE/EN übersetzen kann."""

from fastapi import HTTPException


class AppError(HTTPException):
    def __init__(self, status_code: int, code: str, **params: object) -> None:
        super().__init__(status_code=status_code, detail={"code": code, "params": params})


def not_found(code: str, **params: object) -> AppError:
    return AppError(404, code, **params)


def conflict(code: str, **params: object) -> AppError:
    return AppError(409, code, **params)


def bad_request(code: str, **params: object) -> AppError:
    return AppError(400, code, **params)
