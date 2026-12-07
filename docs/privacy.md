# Privacy policy – CarLearn

As of: December 2026

**In short:** CarLearn does not collect personal data and contains no tracking, no advertising and no analytics SDKs. No data is transmitted to the developer.

## App (Android, Android Auto)

- **Stored locally:** imported learning packages, listening position, last played chapter and bookmarks. Everything is kept in the device's private app storage. Android backups are disabled (`allowBackup=false`).
- **Network:** in the current version, the app downloads nothing from the internet. Once connected to CarLearn Studio (planned), it talks only to **your own PC on the local network**, encrypted (TLS with a pinned certificate). Unencrypted traffic is blocked.
- **Permissions:** playback in a foreground service (media), wake lock. No access to location, contacts, microphone or camera. The file import uses the system file picker and grants access only to the selected file.
- **Android Auto:** the app provides title, artwork and playback status of the media session. Google processes this data according to Android Auto's own terms.

## CarLearn Studio (PC)

Studio runs on your own computer. It fetches public pages from `learn.microsoft.com` and sends their content for processing to the AI model of **GitHub Copilot** under your own GitHub account. GitHub's privacy policy applies to this. Speech synthesis and MP3 generation run offline.

## Contact

Please submit questions and concerns as an issue at [github.com/harrybin/CarLearn](https://github.com/harrybin/CarLearn/issues).
