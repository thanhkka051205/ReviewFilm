# Video Shotcraft in Review Studio 7.44

Upstream project [Vincentwei1021/video-shotcraft](https://github.com/Vincentwei1021/video-shotcraft/tree/94b137823f3ecc727b72b15bab47877f99f4d2b2), commit 94b137823f3ecc727b72b15bab47877f99f4d2b2, Apache License 2.0. See LICENSE in this directory.

* audio.py retains require_audio_tools(), analyze() and digest() from assets/scripts/sfx-source.py. The import section is reduced. Network search and download, publishing, asset catalog and command line code were removed. No upstream audio, fonts, logos or demos are distributed here.
* pipeline.md, aesthetic-rules.md and final-review.md are the corresponding upstream reference documents in Chinese. They document the original product workflow. Their scope includes third-party review, scene templates and other tasks outside Studio. The app does not execute these documents.
* ../../shotcraft744.py is a project-specific implementation and adaptation of the quality checks, using the existing edit decisions, evidence and FFmpeg pipeline. The upstream analyzer measures the final track for short outputs. A vectorized adaptation processes individual voices and streams longer mixes with capped sample buffers. No external service or Remotion dependency is used for these checks.
* ../../review744.py and ../../batch741.py provide episode context, validation boundaries, state, retries and manual review. ../../output741.py runs the final checks before putting deliverables in the ZIP. ../../web/app741.js links evidence and findings to the timeline or relevant editor.

| Upstream reference | Local adaptation |
|---|---|
| B1, B2, B4 | Cue identity and timing, cut overlaps, ordering and duration, SRT round trip |
| S1, F1, F2, C1 | Scene references, repeated lines, draft text and unverified quotes |
| D2, P4, Q11 | Pattern checks for potential secrets, publishing fields, thumbnail decoding, approximate size warning |
| A3, A5, A6, A9 | Time offsets, per-channel level, 10 ms energy windows and leading silence |
| Q2 and final review | Decode, frame numbers, representative samples, contact sheet, per-stage findings |

The codes are references to the design criteria. These checks do not amount to independent human review or certification of aesthetic, semantic or factual accuracy. Review Studio uses no Freesound, BGM or third-party publishing endpoints as part of this adaptation. No new requirement for user accounts or paid services is introduced by these checks.
