# Security

SHEAradio plays addresses submitted by strangers, so it treats them that way: only `http` and `https` streams (plus its own shortwave
and hydrophone connections) are opened, ffmpeg is limited to the same, names and titles are stripped of control characters, and
voice downloads are checked against known SHA-256 sums. The remote control is a socket only your user can open.

Shea FM opens a small web server only when you go on the air, and only for this computer unless you choose your network. It serves one page, the stream and the song title, takes no input
and reads no files. The microphone is open only while you talk. A mail password is kept in a file only you can read, and is never sent over an unencrypted connection. What a language model
writes is only spoken, shown, or used as a search in the station book.

Found a hole? Please use GitHub's private reporting: Security > Report a vulnerability.
