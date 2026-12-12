# YouTube Publishing Setup

The platform can cross-publish its generated **Reel MP4** to YouTube. The first integration targets YouTube Shorts-compatible vertical video; the same video file is uploaded (no second AI generation). Carousel PNGs and PDF guides are not uploaded as videos.

## 1. Create the Google API project

1. Open the [Google Cloud Console](https://console.cloud.google.com/).
2. Create/select a project and enable **YouTube Data API v3**.
3. Configure the OAuth consent screen. Add your Google account as a test user while the app is in Testing.
4. Create an OAuth Client ID. Choose **Desktop app** for the one-time local authorization flow.
5. Download the OAuth client JSON file as `client_secrets.json`.

Official guides: [YouTube API authorization](https://developers.google.com/youtube/data/guides/authentication) and [uploading a video](https://developers.google.com/youtube/data/guides/uploading_a_video).

## 2. Authorize the YouTube channel once

Install the upload dependencies locally:

```bash
pip install -r requirements.txt
pip install google-api-python-client google-auth-oauthlib google-auth-httplib2
```

Use Google's official Python upload sample / OAuth flow with the `youtube.upload` scope to authorize the channel and save the resulting authorized-user JSON. The JSON must contain `client_id`, `client_secret`, `refresh_token`, `token_uri`, and the granted `scopes`. Do not commit either OAuth file to Git.

## 3. Add the GitHub Actions secret

In the repository, open **Settings → Secrets and variables → Actions → New repository secret**:

- Name: `YOUTUBE_OAUTH_TOKEN_JSON`
- Value: the complete authorized-user token JSON created in step 2.

The workflow uses the refresh token to renew short-lived access tokens. Keep the secret private and revoke access from your Google Account security page if it is ever exposed.

## 4. Run the workflow

Open **Actions → Generate and Publish YouTube Reel → Run workflow**. Enter the topic and choose visibility. Start with **private** or **unlisted**. The `confirm_publish` checkbox must be checked; otherwise the job is intentionally skipped.

The workflow generates one Reel with `AUTO_PUBLISH=false`, then uploads that MP4 to YouTube. It does not enable or trigger Instagram publishing. Upload is resumable and subscriber notifications are disabled for the initial integration.

## Important notes

- A YouTube API project that has not passed Google's compliance audit may have uploads restricted to private visibility. If public uploads are rejected or remain private, complete the required API audit; do not work around the restriction.
- YouTube Shorts classification is determined by YouTube. Use vertical/square video and meet YouTube's current Shorts duration/format rules; the workflow does not force a Short classification.
- This workflow uploads the generated Reel only. A carousel is not a video; a future enhancement can render carousel slides into a narrated/animated MP4.
- The upload job requires a valid refresh token. If authorization is revoked or expires, repeat the OAuth authorization and replace the GitHub secret.
- The workflow is manual and requires an explicit confirmation checkbox. No automatic YouTube publishing schedule is enabled.
