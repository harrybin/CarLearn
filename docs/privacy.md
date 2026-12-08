# Privacy policy – LearnOnTheRoad

As of: December 2026

**In short:** LearnOnTheRoad does not collect personal data and contains no tracking, no advertising and no analytics SDKs. No data is transmitted to the developer.

## App (Android, Android Auto)

- **Stored locally:** imported learning packages, listening position, last played chapter and bookmarks. Everything is kept in the device's private app storage. Android backups are disabled (`allowBackup=false`).
- **Network:** optional package transfer connects to **your own PC** running LearnOnTheRoad Studio (TLS with a pinned certificate), or to **your configured Hermes host** over HTTPS. Offline playback needs no network. Unencrypted traffic is blocked.
- **Permissions:** playback in a foreground service (media), wake lock. No access to location, contacts, microphone or camera. The file import uses the system file picker and grants access only to the selected file.
- **Android Auto:** the app provides title, artwork and playback status of the media session. Google processes this data according to Android Auto's own terms.

## LearnOnTheRoad Studio (PC)

Studio runs on your own computer. It fetches public pages from `learn.microsoft.com` and sends their content for processing to the AI model of **GitHub Copilot** under your own GitHub account. GitHub's privacy policy applies to this. Speech synthesis and MP3 generation run offline.

## Contact

Please submit questions and concerns as an issue at [github.com/harrybin/LearnOnTheRoad](https://github.com/harrybin/LearnOnTheRoad/issues).
