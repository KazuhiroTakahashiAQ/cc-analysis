# 0020: v1/v2併存の廃止に伴い、共有コア部品をcc_profiler2/core配下へ物理移動

## Status
Accepted

## Context
ADR-0011以降の記述は「v2はv1のコード(`src/cc_profiler/`)には手を入れず、jsonl_reader/merge/tokenizer/discovery/errors/models/subagent_linker、およびmetrics.session_metrics/toolresult_metrics/driftをimportで再利用する」という前提に立っていた。v1は役目を終えたため`src/cc_profiler/`を完全に削除することになったが、上記モジュールはv2から直接importされており、単純に削除するとv2が動作しなくなることが判明した。

## Decision
削除対象のv1モジュールのうちv2が依存する9個(`errors.py`, `jsonl_reader.py`, `tokenizer.py`, `discovery.py`, `models.py`, `merge.py`, `subagent_linker.py`, `metrics/session_metrics.py`, `metrics/toolresult_metrics.py`, `metrics/drift.py`)を、内容(アルゴリズム・データ構造)を変更せずに`src/cc_profiler2/core/`(および`core/metrics/`)へ物理移動し、import経路のみ`cc_profiler.*`から`cc_profiler2.core.*`に書き換えた。`cc_profiler2/models.py`や`cc_profiler2/metrics/session_metrics.py`と同名衝突を避けるため、フラット配置ではなく`core`サブパッケージとして分離した。v1専用で他から参照されなかった`config.py`/`cli.py`/`__main__.py`/`narrative.py`/`schema_meta.py`/`writers/`一式は移植せず削除した。

## Consequences
- v2は`src/cc_profiler/`に一切依存せず単独で動作する。ADR-0011〜0018が言及する「v1のコアをimport再利用」という記述は、実体としては「`cc_profiler2.core`配下の同一実装を利用」に読み替える。
- v1専用ドキュメント(`docs/spec.md`, `docs/design.md`, ADR-0001〜0010)は削除せず`docs/archive/`へ移動して保持した。今後v1由来のアルゴリズムの経緯を追う場合は`docs/archive/adr/`を参照する。
- `cc_profiler2/core/`配下のモジュールは今後cc_profiler2の一部として保守する。将来この部品を独立共有パッケージに切り出す必要が生じた場合は、その時点で別途ADRを起こす。
