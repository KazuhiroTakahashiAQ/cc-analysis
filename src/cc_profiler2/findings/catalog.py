"""ボトルネック候補カタログ(spec2 §9)の三点セット評価。

各候補について「記述指標+支持シグナル+反証シグナル+交絡候補」を組で出す
(spec2 §7)。ここは表データ(SessionProfileV2/明細行/集計行)のみを入力とし、
生JSONLには触れない(v1 narrative.pyと同じモジュール境界原則)。

JSONL外[X]のシグナル(例: 出力がその後の編集判断に参照されたか)は評価不能の
まま「未確定(要目視)」として明示する(spec2 §7: 未評価の候補は未確定と明示)。
"""

from __future__ import annotations

from cc_profiler2.config import RunConfigV2
from cc_profiler2.models import (
    ConcentrationRow,
    ErrorDetailRow,
    FindingBlock,
    RedundantReadRow,
    RepeatedCommandRowV2,
    SessionProfileV2,
    SubagentDetailRow,
)

_MAX_SESSIONS_PER_CANDIDATE = 3


def _fmt(value, digits: int = 2) -> str:
    if value is None:
        return "n/a"
    if isinstance(value, float):
        return f"{value:.{digits}f}"
    return str(value)


def _pct(value: float | None) -> str:
    return "n/a" if value is None else f"{value * 100:.0f}%"


def _date(profile: SessionProfileV2) -> str:
    return profile.start_ts[:10]


def _top_profiles(
    profiles: list[SessionProfileV2], key, minimum: float = 0
) -> list[SessionProfileV2]:
    candidates = [p for p in profiles if (key(p) or 0) > minimum]
    candidates.sort(key=lambda p: key(p) or 0, reverse=True)
    return candidates[:_MAX_SESSIONS_PER_CANDIDATE]


def build_findings(
    profiles: list[SessionProfileV2],
    repeated_rows: list[RepeatedCommandRowV2],
    subagent_rows: list[SubagentDetailRow],
    redundant_rows: list[RedundantReadRow],
    error_rows: list[ErrorDetailRow],
    concentration_rows: list[ConcentrationRow],
    config: RunConfigV2,
) -> list[FindingBlock]:
    blocks: list[FindingBlock] = []
    blocks += _s0_concentration(concentration_rows, config)
    blocks += _c1a_single_large_output(profiles)
    blocks += _c1b_repeated_output(profiles, repeated_rows)
    blocks += _c2_fixed_overhead(profiles)
    blocks += _c3_bloated_session(profiles)
    blocks += _c4_thinking(profiles)
    blocks += _c5_subagents(profiles, subagent_rows)
    blocks += _c6_errors(profiles, error_rows)
    blocks += _c7_redundant_reads(profiles, redundant_rows)
    blocks += _c8_cache_churn(profiles)
    blocks += _c9_model_mismatch(profiles)
    return blocks


# --- 横断 ---


def _s0_concentration(
    rows: list[ConcentrationRow], config: RunConfigV2
) -> list[FindingBlock]:
    tp = next(
        (r for r in rows if r.dimension == "session" and r.proxy == "throughput" and r.k == config.top_k),
        None,
    )
    ng = next(
        (r for r in rows if r.dimension == "session" and r.proxy == "newgen" and r.k == config.top_k),
        None,
    )
    if tp is None or ng is None:
        return []

    def label(share: float) -> str:
        return "episodic(特定作業への集中)" if share >= 0.5 else "systemic(分散・習慣/固定構成)"

    block = FindingBlock(
        candidate_id="S0",
        title="集中度(最初に見る)",
        session_id=None,
        date="",
        project="(全体)",
        description=[
            f"スループット系: 上位{tp.k}セッションが総消費の{_pct(tp.top_share)}を占有 → {label(tp.top_share)} [R]",
            f"新規生成系: 上位{ng.k}セッションが総消費の{_pct(ng.top_share)}を占有 → {label(ng.top_share)} [P]",
            f"上位セッション(スループット系): {tp.top_keys}",
        ],
        supports=["両系統で占有率が近ければ読み方(episodic/systemic)は頑健"],
        refutes=[
            "両系統の乖離が大きい場合、キャッシュ読取の寄与が支配的。"
            "レート制限への実効影響は要再評価(spec2 §6: 単系統での断定禁止)"
        ],
        confounds=["30日窓内のカバレッジ欠落(coverage.csv参照)で占有率が歪む"],
        status="読み方の指針(候補ではない)",
        note="→ episodicなら該当セッションの個別候補(C1〜C9)を、systemicならC2/操作習慣系を先に読む。",
    )
    return [block]


# --- 個別候補 ---


def _c1a_single_large_output(profiles: list[SessionProfileV2]) -> list[FindingBlock]:
    blocks = []
    for p in _top_profiles(profiles, lambda p: p.top_toolresult_tokens):
        blocks.append(
            FindingBlock(
                candidate_id="C1a",
                title="単発の巨大ツール出力",
                session_id=p.session_id,
                date=_date(p),
                project=p.project,
                description=[
                    f"最大tool_result: {p.top_toolresult_tool} {p.top_toolresult_tokens:,} tokens [R]",
                    f"tool_resultトークン比率: {_pct(p.toolresult_token_share)} [R]",
                ],
                supports=[
                    f"tool_result比率が{_pct(p.toolresult_token_share)}と高く、以降のターンでCRに乗り続けた可能性"
                    f"(peak_context_est {p.peak_context_est:,})",
                ],
                refutes=[
                    f"compaction疑い {p.compaction_events} 回(>0なら出力が途中で除去された可能性)",
                ],
                confounds=[
                    f"反復コマンドの1回分の可能性(repeated_cmd_top: {p.repeated_cmd_top or 'なし'} → C1b)",
                    f"最大出力のツールが{p.top_toolresult_tool}のため、Read由来なら冗長読込(→ C7)",
                    "出力がその後の編集判断に参照されたかはJSONL外 [X]",
                ],
                status="未確定(参照実態は要目視)",
                note="→ 断定しない。比率が高く除去痕跡が無ければ、出力の要約/絞り込みの削減余地シグナル。",
            )
        )
    return blocks


def _c1b_repeated_output(
    profiles: list[SessionProfileV2], repeated_rows: list[RepeatedCommandRowV2]
) -> list[FindingBlock]:
    by_session = {p.session_id: p for p in profiles}
    top_rows = sorted(repeated_rows, key=lambda r: r.cum_tokens, reverse=True)
    blocks = []
    for row in top_rows[:_MAX_SESSIONS_PER_CANDIDATE]:
        p = by_session.get(row.session_id)
        if p is None:
            continue
        supports = [
            f"実行{row.exec_count}回・累積{row.cum_tokens:,} tokens(平均{row.avg_tokens:,.0f})[R]",
        ]
        refutes = []
        if row.output_diff_score is not None:
            if row.output_diff_score <= 0.2:
                supports.append(
                    f"output_diff_score {row.output_diff_score:.2f}(毎回ほぼ同一ログの再取得)[F]"
                )
            elif row.output_diff_score >= 0.5:
                refutes.append(
                    f"output_diff_score {row.output_diff_score:.2f}(毎回出力が実質的に異なり再取得に意味)[F]"
                )
            else:
                refutes.append(
                    f"output_diff_score {row.output_diff_score:.2f}(中間値、どちらとも言えない)[F]"
                )
        if row.cum_tokens > p.top_toolresult_tokens:
            supports.append(
                f"累積が単発最大({p.top_toolresult_tokens:,})を上回る"
            )
        else:
            refutes.append(
                f"累積が単発最大({p.top_toolresult_tokens:,})を下回る(単発型 → C1a)"
            )
        blocks.append(
            FindingBlock(
                candidate_id="C1b",
                title="反復ツール出力",
                session_id=row.session_id,
                date=_date(p),
                project=p.project,
                description=[
                    f"cmd_key `{row.cmd_key}`(例: `{row.example_command[:80]}`)[R]",
                ],
                supports=supports,
                refutes=refutes,
                confounds=[
                    f"セッションのtool_error_rate {_pct(p.tool_error_rate)}"
                    "(高ければ反復の実体は失敗リトライ → C6)",
                ],
                status="候補",
                note="→ 断定しない。diffが小さく累積が大きいなら、出力の絞り込み(--quiet等)の削減余地シグナル。",
            )
        )
    return blocks


def _c2_fixed_overhead(profiles: list[SessionProfileV2]) -> list[FindingBlock]:
    if not profiles:
        return []
    baselines = sorted(p.structural_baseline for p in profiles)
    median_baseline = baselines[len(baselines) // 2]
    blocks = []
    for p in _top_profiles(profiles, lambda p: p.structural_baseline):
        short = p.duration_min < 10
        supports = [
            f"初回CC {p.structural_baseline:,} tokens(全セッション中央値 {median_baseline:,})[P]",
        ]
        if short:
            supports.append(
                f"duration {p.duration_min:.0f}分の短いセッションでも同じ固定費を支払っている(systemic側)"
            )
        blocks.append(
            FindingBlock(
                candidate_id="C2",
                title="固定オーバーヘッド",
                session_id=p.session_id,
                date=_date(p),
                project=p.project,
                description=[
                    f"structural_baseline(初回リクエストCC)= {p.structural_baseline:,} tokens [P]",
                ],
                supports=supports,
                refutes=[
                    f"peak_context_est {p.peak_context_est:,} が baseline比 "
                    f"{_fmt(p.peak_context_est / p.structural_baseline if p.structural_baseline else None, 1)}倍"
                    "(大きければ消費の主因は固定費でなく蓄積 → C3)",
                ],
                confounds=[
                    "初回に巨大ファイルを1つReadしただけの可能性(固定構成でなく単発 → C1a)",
                    "内訳(system/tools/MCP/CLAUDE.md)はJSONLから分離不能 [X]。厳密は /context で確認",
                ],
                status="未確定(内訳は/context要確認)",
                note="→ 断定しない。中央値ごと高いならCLAUDE.md/MCP構成の見直しがA/B候補。",
            )
        )
    return blocks


def _c3_bloated_session(profiles: list[SessionProfileV2]) -> list[FindingBlock]:
    blocks = []
    for p in _top_profiles(profiles, lambda p: p.peak_context_est):
        supports = []
        if p.cwd_change_count or p.branch_change_count:
            supports.append(
                f"cwd変化{p.cwd_change_count}回・branch変化{p.branch_change_count}回"
                "(話題が変わっているのに/clearしていない疑い)[R]"
            )
        if p.compaction_events == 0:
            supports.append("compaction疑い0回(CRが頭打ちせず単調増加の可能性)[P]")
        refutes = []
        if p.compaction_events > 0:
            refutes.append(
                f"compaction疑い{p.compaction_events}回(適切に効いて頭打ちした可能性)[P]"
            )
        if not p.cwd_change_count and not p.branch_change_count:
            refutes.append("cwd/branchが一貫(単一タスクで増加は作業の必然の可能性)[R]")
        blocks.append(
            FindingBlock(
                candidate_id="C3",
                title="未整理・肥大セッション",
                session_id=p.session_id,
                date=_date(p),
                project=p.project,
                description=[
                    f"turns {p.turns}、peak_context_est {p.peak_context_est:,} tokens、"
                    f"duration {p.duration_min:.0f}分 [R]",
                ],
                supports=supports,
                refutes=refutes,
                confounds=[
                    f"増加の主因が特定出力の可能性(tool_result比率 {_pct(p.toolresult_token_share)} → C1)",
                    f"thinking累積(thinking_block_count {p.thinking_block_count} → C4)",
                ],
                status="候補",
                note="→ 断定しない。話題転換点で/clearするA/Bが検証手段(spec2 §11)。",
            )
        )
    return blocks


def _c4_thinking(profiles: list[SessionProfileV2]) -> list[FindingBlock]:
    blocks = []
    for p in _top_profiles(profiles, lambda p: p.thinking_block_count):
        blocks.append(
            FindingBlock(
                candidate_id="C4",
                title="thinking過多",
                session_id=p.session_id,
                date=_date(p),
                project=p.project,
                description=[
                    f"thinkingブロック{p.thinking_block_count}個、"
                    f"テキスト推定{p.thinking_tokens_est:,} tokens、"
                    f"signature {p.thinking_signature_bytes_est:,} bytes [P]",
                ],
                supports=[
                    f"軽作業(edit_count {p.edit_count})にしてはブロック数が多い場合は支持",
                ],
                refutes=[
                    "難易度の高い設計/デバッグならthinkingは結論に寄与(正当な消費)",
                ],
                confounds=[
                    "thinkingテキストはJSONLにほぼ保存されず(ADR-0004)、課金実額は復元不能 [X]。"
                    "ブロック数は頻度の代理でしかない",
                ],
                status="未確定(実額評価は不能)",
                note="→ 断定しない。実額はOTel等の別経路でのみ検証可能(spec2 §13)。",
            )
        )
    return blocks


def _c5_subagents(
    profiles: list[SessionProfileV2], subagent_rows: list[SubagentDetailRow]
) -> list[FindingBlock]:
    rows_by_session: dict[str, list[SubagentDetailRow]] = {}
    for row in subagent_rows:
        rows_by_session.setdefault(row.session_id, []).append(row)

    blocks = []
    for p in _top_profiles(profiles, lambda p: p.subagent_tokens_est):
        agents = rows_by_session.get(p.session_id, [])
        if not agents:
            continue
        share = (
            p.subagent_tokens_est / (p.throughput_tokens + p.subagent_tokens_est)
            if (p.throughput_tokens + p.subagent_tokens_est)
            else None
        )
        avg_turns = sum(a.turns for a in agents) / len(agents)
        max_turns = max(a.turns for a in agents)
        exclusive_total = sum(a.exclusive_files for a in agents)
        supports = []
        if p.subagent_ctx_overlap_rate is not None and p.subagent_ctx_overlap_rate >= 0.3:
            supports.append(
                f"親子の文脈重複率 {_pct(p.subagent_ctx_overlap_rate)}(親と同じファイルを再Read)[P]"
            )
        if avg_turns <= 2:
            supports.append(f"平均サブエージェント {avg_turns:.1f} ターン(浅い=分業の実体が薄い)[R]")
        refutes = []
        if exclusive_total:
            refutes.append(f"排他ファイル {exclusive_total} 件(並列分業の実体)[P]")
        if max_turns >= 5:
            refutes.append(f"最深サブエージェント {max_turns} ターン(実質的な分担)[R]")
        if p.subagent_ctx_overlap_rate is not None and p.subagent_ctx_overlap_rate < 0.3:
            refutes.append(f"文脈重複率 {_pct(p.subagent_ctx_overlap_rate)} と低い [P]")
        blocks.append(
            FindingBlock(
                candidate_id="C5",
                title="サブエージェント多用",
                session_id=p.session_id,
                date=_date(p),
                project=p.project,
                description=[
                    f"サブエージェント{p.subagent_count}体、帰属 {p.subagent_tokens_est:,} tokens"
                    f"(親+子の{_pct(share)})[R]",
                ],
                supports=supports,
                refutes=refutes,
                confounds=[
                    f"tool_error_rate {_pct(p.tool_error_rate)}(高ければ分業でなく失敗膨張 → C6)",
                    f"モデル {p.models}(Opusはサブエージェント過剰生成の既知傾向)",
                ],
                status="候補",
                note="→ 断定しない。重複が高く浅いなら削減余地の示唆。確定はサブエージェント有/無のA/B(spec2 §11)。",
            )
        )
    return blocks


def _c6_errors(
    profiles: list[SessionProfileV2], error_rows: list[ErrorDetailRow]
) -> list[FindingBlock]:
    rows_by_session: dict[str, list[ErrorDetailRow]] = {}
    for row in error_rows:
        rows_by_session.setdefault(row.session_id, []).append(row)

    blocks = []
    for p in _top_profiles(profiles, lambda p: p.tool_error_rate):
        rows = rows_by_session.get(p.session_id, [])
        worst = max(rows, key=lambda r: r.retry_loop_len, default=None)
        supports = []
        if worst and worst.retry_loop_len >= 2:
            supports.append(
                f"最長リトライ連鎖 {worst.retry_loop_len}(tool: {worst.tool}、類似input反復)[F]"
            )
        error_tokens = sum(r.tokens for r in rows)
        if error_tokens:
            supports.append(f"エラー系トークン {error_tokens:,}(エラー+リトライ)[P]")
        refutes = []
        if not worst or worst.retry_loop_len <= 1:
            refutes.append("リトライ連鎖なし(エラーは散発で手戻りの実体が薄い)[F]")
        blocks.append(
            FindingBlock(
                candidate_id="C6",
                title="失敗・手戻り",
                session_id=p.session_id,
                date=_date(p),
                project=p.project,
                description=[
                    f"tool_error_rate {_pct(p.tool_error_rate)} [P]",
                ],
                supports=supports,
                refutes=refutes,
                confounds=[
                    "エラーでなく正当な反復(→ C1b)",
                    "リトライ判定は類似度閾値依存で誤検出しうる [F](単独で結論に使わない)",
                ],
                status="候補",
                note="→ 断定しない。同一エラーの反復が支持されるなら、エラー原因の恒久対処が削減余地シグナル。",
            )
        )
    return blocks


def _c7_redundant_reads(
    profiles: list[SessionProfileV2], redundant_rows: list[RedundantReadRow]
) -> list[FindingBlock]:
    rows_by_session: dict[str, list[RedundantReadRow]] = {}
    for row in redundant_rows:
        rows_by_session.setdefault(row.session_id, []).append(row)

    blocks = []
    for p in _top_profiles(profiles, lambda p: p.redundant_read_tokens):
        rows = rows_by_session.get(p.session_id, [])
        worst = max(rows, key=lambda r: r.reloaded_tokens, default=None)
        justified = sum(r.justified_count for r in rows)
        blocks.append(
            FindingBlock(
                candidate_id="C7",
                title="冗長読込",
                session_id=p.session_id,
                date=_date(p),
                project=p.project,
                description=[
                    f"冗長再Read合計 {p.redundant_read_tokens:,} tokens [R]"
                    + (
                        f"(最大: {worst.file_path} ×{worst.redundant_count}回 "
                        f"{worst.reloaded_tokens:,} tokens)"
                        if worst
                        else ""
                    ),
                ],
                supports=[
                    "同一内容(ハッシュ一致)のフルロード反復のみをカウント済み [R]",
                ],
                refutes=[
                    f"編集後/内容変化後の正当な再読は {justified} 回(冗長分から除外済み)[R]",
                ],
                confounds=[
                    "ツール側の自動再読の可能性(操作習慣でなく挙動)",
                ],
                status="候補",
                note="→ 断定しない。同一ファイルの部分読み(offset/limit)活用が削減余地シグナル。",
            )
        )
    return blocks


def _c8_cache_churn(profiles: list[SessionProfileV2]) -> list[FindingBlock]:
    blocks = []
    for p in _top_profiles(profiles, lambda p: p.cc_churn_turns):
        supports = []
        if p.cc_decay_ratio is not None and p.cc_decay_ratio >= 0.8:
            supports.append(
                f"CC/(CR+1)の後半/前半比 {p.cc_decay_ratio:.2f}(後半でもCCが減衰しない)[P]"
            )
        if p.cc_gap_spike_count:
            supports.append(
                f"5分超ギャップ直後のCCスパイク {p.cc_gap_spike_count} 回(TTL失効の満額再課金疑い)[R]"
            )
        refutes = []
        if p.cc_decay_ratio is not None and p.cc_decay_ratio < 0.8:
            refutes.append(
                f"CC/(CR+1)の後半/前半比 {p.cc_decay_ratio:.2f}(初回中心で以降はCR主体=キャッシュ有効)[P]"
            )
        blocks.append(
            FindingBlock(
                candidate_id="C8",
                title="キャッシュ失効・チャーン",
                session_id=p.session_id,
                date=_date(p),
                project=p.project,
                description=[
                    f"cc_churn_turns {p.cc_churn_turns}(初回以降にCC>0のターン数)、"
                    f"hit_rate_proxy {_pct(p.hit_rate_proxy)} [R]",
                ],
                supports=supports,
                refutes=refutes,
                confounds=[
                    f"モデル切替(models: {p.models})[R]、"
                    f"compaction疑い {p.compaction_events} 回 [P]、"
                    "MCP抜き差し(transcriptに出ない場合あり)[P] — 原因照合まで断定しない",
                ],
                status="候補",
                note="→ 断定しない。ギャップスパイクが多いなら5分内の連続作業/明示的な区切りがA/B候補。",
            )
        )
    return blocks


def _c9_model_mismatch(profiles: list[SessionProfileV2]) -> list[FindingBlock]:
    flagged = [p for p in profiles if p.model_mismatch_flag]
    flagged.sort(key=lambda p: p.throughput_tokens, reverse=True)
    blocks = []
    for p in flagged[:_MAX_SESSIONS_PER_CANDIDATE]:
        blocks.append(
            FindingBlock(
                candidate_id="C9",
                title="モデル選択ミスマッチ",
                session_id=p.session_id,
                date=_date(p),
                project=p.project,
                description=[
                    f"flag: {p.model_mismatch_flag}(models: {p.models}、"
                    f"turns {p.turns}、edit {p.edit_count}、error率 {_pct(p.tool_error_rate)})[F]",
                ],
                supports=[
                    "軽作業×Opus(過剰)または高エラー×Haiku(過少)のヒューリスティック一致",
                ],
                refutes=[
                    "複雑度に見合った選択の可能性(短くても高難度の相談等はプロキシに出ない)",
                ],
                confounds=[
                    "複雑度プロキシ(ターン数・編集数)自体が粗い [F](単独で結論に使わない)",
                ],
                status="未確定([F]単独)",
                note="→ 断定しない。[R]観点(消費・エラー率)と一致したときのみ採用(spec2 §13)。",
            )
        )
    return blocks
