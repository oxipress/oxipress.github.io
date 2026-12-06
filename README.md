# oxipress.github.io

The development status page of [Oxipress](https://github.com/oxipress/oxipress)
(WordPress without PHP, in Rust and Go): <https://oxipress.github.io/>.

- `tools/measure.py` measures, from the source code, how much of WordPress
  each edition covers and what is still missing (see the docstring for the
  method). `data/status.json` is its output.
- `data/compat.json` and `data/bench.json` hold the compatibility and speed
  results until the shared test suite publishes them automatically.
- `tools/build.py` renders `index.html` (English and Portuguese).
- `.github/workflows/pages.yml` downloads WordPress from wordpress.org
  (checksum verified), measures, builds and publishes on every push, daily,
  and when a code repository sends a `code-updated` dispatch.

Run locally:

```bash
(cd ../oxipress && RUSTFLAGS="--force-warn dead_code" cargo check --workspace --message-format=short) 2> dead.txt
python3 -I tools/measure.py --wp path/to/wordpress-7.1.5 --wp-baseline path/to/wordpress-7.1.4 \
  --rust ../oxipress --go ../gopress --rust-dead dead.txt > data/status.json
python3 -I tools/build.py
```
