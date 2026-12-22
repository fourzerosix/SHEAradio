# Security

SHEAradio plays addresses submitted by strangers, so it treats them that way: only `http` and `https` streams (plus its own shortwave
and hydrophone connections) are opened, ffmpeg is limited to the same, names and titles are stripped of control characters, and
voice downloads are checked against known SHA-256 sums. The remote control is a socket only your user can open.

Found a hole? Please use GitHub's private reporting: Security > Report a vulnerability.
