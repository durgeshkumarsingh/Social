# Social Media Sharing Tool

Simple CLI utility to share one post to:

- Instagram
- YouTube
- Facebook

## Files

- `social_share_tool.py` - main CLI script
- `requirements.txt` - Python dependencies

## 1) Install dependencies

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## 2) Configure credentials

You can export variables directly or put them in a `.env` file and use `--env-file .env`.

### Facebook (required if posting to Facebook)

- `FACEBOOK_PAGE_ID`
- `FACEBOOK_ACCESS_TOKEN`
- Optional: `FACEBOOK_API_VERSION` (default: `v20.0`)

### Instagram (required if posting to Instagram)

- `INSTAGRAM_IG_USER_ID`
- `INSTAGRAM_ACCESS_TOKEN`
- Optional: `INSTAGRAM_API_VERSION` (default: `v20.0`)

Instagram publishing in this script uses `image_url`, so provide a public image URL with `--media-url`.

### YouTube (required if posting to YouTube)

- `YOUTUBE_CLIENT_SECRETS_FILE` (path to OAuth client secrets JSON from Google Cloud)
- Optional: `YOUTUBE_TOKEN_FILE` (default: `youtube_token.json`)

On first YouTube upload, OAuth flow will open to authorize access and save token locally.

## 3) Usage

### Post to Facebook + Instagram

```bash
python social_share_tool.py \
  --platforms facebook instagram \
  --caption "New product launch is live!" \
  --link "https://example.com/new-product" \
  --media-url "https://example.com/assets/product.jpg" \
  --env-file .env
```

### Upload to YouTube

```bash
python social_share_tool.py \
  --platforms youtube \
  --caption "Full walkthrough of our new product." \
  --youtube-title "New Product Walkthrough" \
  --video-path "./videos/walkthrough.mp4" \
  --youtube-privacy-status unlisted \
  --env-file .env
```

### Dry run (validate and print payloads without posting)

```bash
python social_share_tool.py \
  --platforms facebook instagram youtube \
  --caption "Cross-platform announcement post" \
  --link "https://example.com" \
  --media-url "https://example.com/post.jpg" \
  --video-path "./videos/announcement.mp4" \
  --dry-run \
  --env-file .env
```

Dry run mode does not call external APIs. If environment variables are missing, the tool uses placeholder values for preview output.

## Notes

- Facebook + Instagram use Meta Graph API access tokens with required page/business permissions.
- Instagram requires a Business/Creator account connected to a Facebook Page.
- YouTube upload requires OAuth consent and YouTube Data API enabled in Google Cloud project.
