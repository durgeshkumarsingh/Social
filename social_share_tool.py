#!/usr/bin/env python3
"""CLI tool to share content to Instagram, YouTube, and Facebook."""

from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import dataclass
from typing import Dict, List, Optional

import requests


DEFAULT_FACEBOOK_API_VERSION = "v20.0"
DEFAULT_INSTAGRAM_API_VERSION = "v20.0"
YOUTUBE_SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]


class ToolError(Exception):
    """Raised when tool input or API interactions fail."""


def _truncate(value: str, limit: int) -> str:
    if len(value) <= limit:
        return value
    return value[: limit - 1] + "…"


@dataclass
class ShareRequest:
    platforms: List[str]
    caption: str
    link: Optional[str]
    media_url: Optional[str]
    video_path: Optional[str]
    youtube_title: Optional[str]
    youtube_privacy_status: str
    dry_run: bool


class FacebookClient:
    def __init__(self, page_id: str, access_token: str, api_version: str = DEFAULT_FACEBOOK_API_VERSION):
        self.page_id = page_id
        self.access_token = access_token
        self.api_version = api_version

    @property
    def endpoint(self) -> str:
        return f"https://graph.facebook.com/{self.api_version}/{self.page_id}/feed"

    def share(self, caption: str, link: Optional[str], dry_run: bool) -> Dict[str, str]:
        payload = {
            "message": caption,
            "access_token": self.access_token,
        }
        if link:
            payload["link"] = link

        if dry_run:
            return {"status": "dry_run", "endpoint": self.endpoint, "payload": json.dumps(payload)}

        response = requests.post(self.endpoint, data=payload, timeout=60)
        _raise_for_graph_error(response, "Facebook post creation failed")
        post_id = response.json().get("id", "unknown")
        return {"status": "ok", "post_id": post_id}


class InstagramClient:
    def __init__(self, ig_user_id: str, access_token: str, api_version: str = DEFAULT_INSTAGRAM_API_VERSION):
        self.ig_user_id = ig_user_id
        self.access_token = access_token
        self.api_version = api_version

    @property
    def media_endpoint(self) -> str:
        return f"https://graph.facebook.com/{self.api_version}/{self.ig_user_id}/media"

    @property
    def publish_endpoint(self) -> str:
        return f"https://graph.facebook.com/{self.api_version}/{self.ig_user_id}/media_publish"

    def share(self, caption: str, media_url: str, dry_run: bool) -> Dict[str, str]:
        create_payload = {
            "caption": caption,
            "image_url": media_url,
            "access_token": self.access_token,
        }

        if dry_run:
            return {
                "status": "dry_run",
                "create_endpoint": self.media_endpoint,
                "publish_endpoint": self.publish_endpoint,
                "payload": json.dumps(create_payload),
            }

        create_response = requests.post(self.media_endpoint, data=create_payload, timeout=60)
        _raise_for_graph_error(create_response, "Instagram container creation failed")
        creation_id = create_response.json().get("id")
        if not creation_id:
            raise ToolError("Instagram API did not return a creation container id.")

        publish_payload = {
            "creation_id": creation_id,
            "access_token": self.access_token,
        }
        publish_response = requests.post(self.publish_endpoint, data=publish_payload, timeout=60)
        _raise_for_graph_error(publish_response, "Instagram publish failed")
        post_id = publish_response.json().get("id", "unknown")
        return {"status": "ok", "creation_id": creation_id, "post_id": post_id}


class YouTubeClient:
    def __init__(self, client_secrets_file: str, token_file: str = "youtube_token.json"):
        self.client_secrets_file = client_secrets_file
        self.token_file = token_file

    def _build_service(self):
        try:
            from google.auth.transport.requests import Request as GoogleAuthRequest
            from google.oauth2.credentials import Credentials
            from google_auth_oauthlib.flow import InstalledAppFlow
            from googleapiclient.discovery import build
        except ModuleNotFoundError as exc:
            raise ToolError(
                "YouTube dependencies are missing. Install with: pip install -r requirements.txt"
            ) from exc

        credentials = None
        if os.path.exists(self.token_file):
            credentials = Credentials.from_authorized_user_file(self.token_file, YOUTUBE_SCOPES)
        if not credentials or not credentials.valid:
            if credentials and credentials.expired and credentials.refresh_token:
                credentials.refresh(GoogleAuthRequest())
            else:
                flow = InstalledAppFlow.from_client_secrets_file(self.client_secrets_file, YOUTUBE_SCOPES)
                credentials = flow.run_local_server(port=0)
            with open(self.token_file, "w", encoding="utf-8") as token_handle:
                token_handle.write(credentials.to_json())
        return build("youtube", "v3", credentials=credentials)

    def share(
        self,
        title: str,
        description: str,
        video_path: str,
        privacy_status: str,
        dry_run: bool,
    ) -> Dict[str, str]:
        if dry_run:
            return {
                "status": "dry_run",
                "title": title,
                "description_preview": _truncate(description, 140),
                "video_path": video_path,
                "privacy_status": privacy_status,
            }
        if not os.path.exists(video_path):
            raise ToolError(f"YouTube video file not found: {video_path}")

        try:
            from googleapiclient.http import MediaFileUpload
        except ModuleNotFoundError as exc:
            raise ToolError(
                "YouTube dependencies are missing. Install with: pip install -r requirements.txt"
            ) from exc

        youtube = self._build_service()
        body = {
            "snippet": {
                "title": title,
                "description": description,
            },
            "status": {
                "privacyStatus": privacy_status,
            },
        }
        media_body = MediaFileUpload(video_path, chunksize=-1, resumable=True)
        request = youtube.videos().insert(part="snippet,status", body=body, media_body=media_body)
        response = request.execute()
        video_id = response.get("id", "unknown")
        return {"status": "ok", "video_id": video_id}


def _raise_for_graph_error(response: requests.Response, context: str) -> None:
    if response.ok:
        return
    message = response.text
    try:
        payload = response.json()
        error = payload.get("error", {})
        message = error.get("message", message)
    except ValueError:
        pass
    raise ToolError(f"{context}. HTTP {response.status_code}: {message}")


def _load_env_file(env_file: Optional[str]) -> None:
    if not env_file:
        return
    try:
        from dotenv import load_dotenv
    except ModuleNotFoundError:
        raise ToolError("python-dotenv is required for --env-file. Install with: pip install -r requirements.txt")
    if not os.path.exists(env_file):
        raise ToolError(f"Environment file not found: {env_file}")
    load_dotenv(env_file)


def _validate_request(request: ShareRequest) -> None:
    if "instagram" in request.platforms and not request.media_url:
        raise ToolError("--media-url is required when sharing to Instagram.")
    if "youtube" in request.platforms and not request.video_path:
        raise ToolError("--video-path is required when sharing to YouTube.")
    if "youtube" in request.platforms and request.youtube_privacy_status not in {"public", "private", "unlisted"}:
        raise ToolError("--youtube-privacy-status must be one of: public, private, unlisted")


def _required_env(name: str, dry_run: bool = False, placeholder: Optional[str] = None) -> str:
    value = os.getenv(name)
    if value:
        return value
    if dry_run:
        return placeholder or f"<{name}>"
    raise ToolError(f"Required environment variable is missing: {name}")


def share(request: ShareRequest) -> Dict[str, Dict[str, str]]:
    results: Dict[str, Dict[str, str]] = {}

    if "facebook" in request.platforms:
        facebook = FacebookClient(
            page_id=_required_env("FACEBOOK_PAGE_ID", dry_run=request.dry_run),
            access_token=_required_env("FACEBOOK_ACCESS_TOKEN", dry_run=request.dry_run),
            api_version=os.getenv("FACEBOOK_API_VERSION", DEFAULT_FACEBOOK_API_VERSION),
        )
        results["facebook"] = facebook.share(caption=request.caption, link=request.link, dry_run=request.dry_run)

    if "instagram" in request.platforms:
        instagram = InstagramClient(
            ig_user_id=_required_env("INSTAGRAM_IG_USER_ID", dry_run=request.dry_run),
            access_token=_required_env("INSTAGRAM_ACCESS_TOKEN", dry_run=request.dry_run),
            api_version=os.getenv("INSTAGRAM_API_VERSION", DEFAULT_INSTAGRAM_API_VERSION),
        )
        results["instagram"] = instagram.share(
            caption=request.caption,
            media_url=request.media_url or "",
            dry_run=request.dry_run,
        )

    if "youtube" in request.platforms:
        client_secrets_file = _required_env("YOUTUBE_CLIENT_SECRETS_FILE", dry_run=request.dry_run)
        token_file = os.getenv("YOUTUBE_TOKEN_FILE", "youtube_token.json")
        youtube = YouTubeClient(client_secrets_file=client_secrets_file, token_file=token_file)
        title = request.youtube_title or _truncate(request.caption, 100)
        results["youtube"] = youtube.share(
            title=title,
            description=request.caption,
            video_path=request.video_path or "",
            privacy_status=request.youtube_privacy_status,
            dry_run=request.dry_run,
        )

    return results


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Share one post to Instagram, YouTube, and Facebook."
    )
    parser.add_argument(
        "--platforms",
        required=True,
        nargs="+",
        choices=["instagram", "youtube", "facebook"],
        help="One or more target platforms.",
    )
    parser.add_argument("--caption", required=True, help="Post caption or description.")
    parser.add_argument("--link", help="Optional link for Facebook post.")
    parser.add_argument("--media-url", help="Public image URL for Instagram.")
    parser.add_argument("--video-path", help="Local video path for YouTube upload.")
    parser.add_argument("--youtube-title", help="Optional YouTube title. Defaults to a truncated caption.")
    parser.add_argument(
        "--youtube-privacy-status",
        default="public",
        choices=["public", "private", "unlisted"],
        help="YouTube privacy status.",
    )
    parser.add_argument(
        "--env-file",
        help="Optional .env file path. Requires python-dotenv.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate and print payloads without calling platform APIs.",
    )
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        _load_env_file(args.env_file)
        request = ShareRequest(
            platforms=args.platforms,
            caption=args.caption,
            link=args.link,
            media_url=args.media_url,
            video_path=args.video_path,
            youtube_title=args.youtube_title,
            youtube_privacy_status=args.youtube_privacy_status,
            dry_run=args.dry_run,
        )
        _validate_request(request)
        results = share(request)
        print(json.dumps({"success": True, "results": results}, indent=2))
        return 0
    except ToolError as exc:
        print(json.dumps({"success": False, "error": str(exc)}, indent=2), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
