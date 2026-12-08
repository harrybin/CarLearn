"""Publishes LearnOnTheRoad to Google Play with the Play Developer API (androidpublisher v3).

  upload:  uploads the AAB plus R8 mapping and releases it on a test track.
  promote: assigns an already uploaded versionCode to another track (production), so production gets the
           exact artifact that was tested; nothing is rebuilt or re-uploaded.

Credentials come from the PLAY_SERVICE_ACCOUNT_JSON environment variable (the service account key's JSON
text); the key is never written to disk or printed. Used by .github/workflows/release-android.yml."""

from __future__ import annotations

import argparse
import json
import os
from collections.abc import Mapping
from typing import Any

SCOPE = "https://www.googleapis.com/auth/androidpublisher"
MAX_NOTES = 500


class PublishError(SystemExit):
    pass


def credentials_info(environ: Mapping[str, str] = os.environ) -> dict[str, Any]:
    raw = environ.get("PLAY_SERVICE_ACCOUNT_JSON", "").strip()
    if not raw:
        raise PublishError(
            "PLAY_SERVICE_ACCOUNT_JSON is not set: link the play-publisher service account to LearnOnTheRoad in the "
            "Play Console and store its JSON key as a repository secret (docs/release.md)."
        )
    try:
        info = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise PublishError(f"PLAY_SERVICE_ACCOUNT_JSON is not valid JSON (line {exc.lineno})") from None
    if not isinstance(info, dict) or info.get("type") != "service_account" or "client_email" not in info:
        raise PublishError("PLAY_SERVICE_ACCOUNT_JSON is not a service account key")
    return info


def service(info: dict[str, Any]) -> Any:
    from google.oauth2 import service_account
    from googleapiclient.discovery import build

    creds = service_account.Credentials.from_service_account_info(info, scopes=[SCOPE])
    return build("androidpublisher", "v3", credentials=creds, cache_discovery=False)


def release_notes(notes: str, languages: list[str]) -> list[dict[str, str]]:
    text = notes.strip()
    if not text:
        return []
    if len(text) > MAX_NOTES:
        raise PublishError(f"release notes are {len(text)} characters; Play allows {MAX_NOTES}")
    return [{"language": lang, "text": text} for lang in languages]


def track_body(track: str, code: int, name: str, status: str, notes: list[dict[str, str]]) -> dict[str, Any]:
    release: dict[str, Any] = {"name": name, "versionCodes": [str(code)], "status": status}
    if notes:
        release["releaseNotes"] = notes
    return {"track": track, "releases": [release]}


def media(path: str) -> Any:
    from googleapiclient.http import MediaFileUpload

    return MediaFileUpload(path, mimetype="application/octet-stream", resumable=True)


def upload_bundle(edits: Any, package: str, edit_id: str, bundle: str, mapping: str | None) -> int:
    response = edits.bundles().upload(packageName=package, editId=edit_id, media_body=media(bundle)).execute()
    code = int(response["versionCode"])
    if mapping and os.path.exists(mapping):
        edits.deobfuscationfiles().upload(
            packageName=package,
            editId=edit_id,
            apkVersionCode=code,
            deobfuscationFileType="proguard",
            media_body=media(mapping),
        ).execute()
    print(f"uploaded {os.path.basename(bundle)} as versionCode {code}")
    return code


def publish(args: argparse.Namespace, edits: Any) -> int:
    languages = [lang.strip() for lang in args.notes_languages.split(",") if lang.strip()]
    notes = release_notes(args.notes, languages)
    edit_id = edits.insert(packageName=args.package, body={}).execute()["id"]
    if args.command == "upload":
        if not args.bundle:
            raise PublishError("upload needs --bundle")
        code = upload_bundle(edits, args.package, edit_id, args.bundle, args.mapping)
        if args.expected_code is not None and code != args.expected_code:
            raise PublishError(f"Play reports versionCode {code}, expected {args.expected_code}")
    else:
        if args.code is None:
            raise PublishError("promote needs --code")
        code = args.code
    edits.tracks().update(
        packageName=args.package,
        editId=edit_id,
        track=args.track,
        body=track_body(args.track, code, args.name, args.status, notes),
    ).execute()
    print(f"{args.track}: versionCode {code} ({args.status})")
    edits.commit(packageName=args.package, editId=edit_id).execute()
    print("edit committed")
    return code


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser()
    p.add_argument("command", choices=["upload", "promote"])
    p.add_argument("--package", required=True)
    p.add_argument("--name", required=True, help="release name shown in the Play Console")
    p.add_argument("--track", required=True)
    p.add_argument("--status", default="completed", choices=["completed", "draft"])
    p.add_argument("--notes", default="")
    p.add_argument("--notes-languages", default="en-US", help="comma-separated Play listing languages")
    p.add_argument("--bundle")
    p.add_argument("--mapping")
    p.add_argument("--expected-code", type=int)
    p.add_argument("--code", type=int)
    return p


def api_error_message(status: int, content: bytes) -> str:
    try:
        error = json.loads(content).get("error", {})
        message = error.get("message", "") if isinstance(error, dict) else ""
    except (ValueError, AttributeError):
        message = ""
    if not isinstance(message, str):
        message = ""
    result = f"Google Play request failed (HTTP {status}): {message or 'no error message returned'}"
    if any(term in message.lower() for term in ("wrong key", "upload key", "certificate fingerprint", "different certificate")):
        result += (
            "\nThe upload certificate may not match Play App Signing. Request the upload-key reset in Play Console "
            "and wait until Google accepts the configured key before retrying. Do not change harrybin.carlearn "
            "or bypass signing (docs/release.md)."
        )
    return result


def main(argv: list[str] | None = None) -> None:
    from googleapiclient.errors import HttpError

    args = parser().parse_args(argv)
    try:
        publish(args, service(credentials_info()).edits())
    except HttpError as exc:
        raise PublishError(api_error_message(exc.resp.status, exc.content)) from None


if __name__ == "__main__":
    main()
