# WanGP: videos and pictures from the graphics card

`bau wangp generate` · code: `src/bau/media/wangp.py`, `src/bau/mcp.py` (`HttpMcpClient`) ·
tests: `tests/test_wangp.py`

WanGP (Wan2GP) makes videos and pictures on a small graphics card. BAU never starts it and never
imports its code: you run WanGP yourself, it serves its own MCP server on 127.0.0.1, and BAU
talks to that server like any other approved, pinned MCP server. Safe-for-work only: the
explicit lane stays on ComfyUI (docs/PICTURES.md) and is not wired to WanGP. A prompt that
refers to a minor is refused before anything is sent.

Facts below were read on **2026-12-30** in WanGP's own API document and licence
(github.com/deepbeepmeep/WanGP, main). Not yet run on the owner's desktop.

## 1. Start WanGP with its MCP server

MCP is off by default. Either tick **Configuration > Agents > Enable MCP with Web UI** and
restart, or start it with:

```bash
python wgp.py --mcp-webui --mcp-port 7866
```

WanGP prints its MCP address at startup (`http://127.0.0.1:8000/mcp` when no port is given).
It speaks Streamable HTTP, API v2.1 by default. WanGP's docs say: keep the address on localhost
or a trusted network, or turn on its MCP OAuth. BAU only accepts a `http://127.0.0.1:PORT/...`
address. A WanGP on a rented or other computer comes through an SSH tunnel to 127.0.0.1.

## 2. Register, approve and pin it (you, once)

```bash
bau registry add mcp examples/mcp-wangp.yaml   # change url first if WanGP printed another
bau set-status mcp wangp APPROVED
bau mcp check wangp                             # lists its tools
bau mcp pin wangp                               # keeps that tool list as the approved one
```

If WanGP's tools change after an update, BAU refuses it until you check and pin again.

## 3. Make one

Export the settings you want from WanGP's web UI (**Export Settings**), save them as a JSON
file with at least `model_type` and `prompt`, then:

```bash
bau wangp generate my-clip.json --name lighthouse        # --ext png for a picture
```

BAU sends the settings with `wait=false`, follows the job (`wangp_session` `get_job`, up to
120 seconds a wait, three hours in all), takes the job's final output, downloads it from the
same 127.0.0.1 address only, and saves `BAU_HOME/artifacts/media/lighthouse.mp4` with its
provenance record (`.provenance.json`: AI-generated, model, job, SHA-256). The file name is also
WanGP's `request_id`, so running the same command again after a lost answer returns the same
job instead of a second one.

## 4. API versions

| WanGP API | Follow a job | Download |
|---|---|---|
| v2.1 (default), v2 | `wangp_session(action="get_job")` | `wangp_session(action="create_file_download")` |
| v1 (`--mcp-api-version 1`) | `wangp_get_job` | `wangp_create_gallery_download` |

BAU picks the version from the tools the server lists. WanGP's docs name v1's calls but not
every field of its answers: the first real v1 run is the check.

## 5. Selling what it makes

WanGP Community License 2.0, plain-English summary: you may sell or license outputs, and you
are asked to credit WanGP when you do. WanGP itself may not be resold or offered as a paid API
or hosted service. Each model's weights keep their own licence.

## Not done yet

- Not run on the owner's desktop: the first `bau wangp generate` there is the real test.
- No Jarvis card or autopilot job uses WanGP yet; it is the owner's command only.
