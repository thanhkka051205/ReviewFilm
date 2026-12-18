# Integrated script components

## AI Content Studio

[naqashafzal/AI-Content-Studio](https://github.com/naqashafzal/AI-Content-Studio) declares the MIT License in the [project README](https://github.com/naqashafzal/AI-Content-Studio#license). A root LICENSE file was unavailable at retrieval. The standard MIT notice with author attribution is supplied in acs743/LICENSE.

- server/core/clip_intelligence.py • Git blob ce3c6c15cb1d64f84bcbc8b6d2990aa7de8621b7. Included as acs743/clip_intelligence.py. Composite scoring uses locally estimated speech density and editorial signals. Its JSON reader also handles fenced replies.
- server/core/explainer_engine.py • Git blob 60ee43312e7e45aa5e9b11ccb11d792a4014e1b9. acs743/explainer.py retains generate_script with a minimal local constructor and log method. The client injected by writers743.py binds the transcript to preselected source clocks and evidence IDs, replaces the requested reply contract and uses a temporary directory for each call.
- The studio, server, publishing, analytics and unrelated cloud agents are outside this integration.

## Movie Narrator

[zcbacxc/movie-narrator](https://github.com/zcbacxc/movie-narrator) • AGPL-3.0-or-later. Copyright 2026 zcbacxc. Complete license and corresponding Python source for the included component are in mn743. The installed studio does not need the rest of Movie Narrator or its web server.

- Prompt declarations and builders from src/movie_narrator/utils/prompts.py, Git blob 0295d2819dd57ec0f0a11f916365d45a11d2569f. The included file was extracted from the [movie-narrator 1.7.0](https://pypi.org/project/movie-narrator/1.7.0/) wheel, SHA-256 c842b3f51e0d8b36a382f85d14ff4d777f81a6bd44b40e1d3feed67466b37047.
- expand.py is a new standalone command-line filter under AGPL-3.0-or-later. Run with Python 3.11 or 3.12, no additional packages required. It reads a single UTF-8 JSON object containing title, duration, style, beats, perspective, character, first and pace. It writes a JSON object containing the expanded narration prompt. The caller provides its own output schema and ordered plot beats. Source is included in editable form. The CLI can be run independently.
- Other commands such as race, imitate, remote inference, media search and full movie generation have not been imported.

The original distribution's dependency notices are retained. The Studio ZIP is a local source distribution. If you redistribute or host modified components, review their individual notices and applicable source distribution requirements.
