import streamlit as st
from collections import Counter
import threading

# --- 初期設定 ---
ROWS = 7                 # 縦の最大席数
COLS = 6                 # 横の最大席数
DEFAULT_PLAYERS = 40     # 初期の参加人数（1〜42）
DEFAULT_MAX_ROUNDS = 5   # 初期の規定ゲーム数
ADMIN_PASSWORD = "1112" # 司会者用パスワード

# --- 全員で共有するゲームデータ ---
class GameState:
    def __init__(self):
        self.lock = threading.Lock()
        # 初期状態は全42席を有効にする
        self.active_seats = {(r, c) for r in range(ROWS) for c in range(COLS)}
        self.reset_game(DEFAULT_MAX_ROUNDS, DEFAULT_PLAYERS)

    def reset_game(self, max_rounds, target_players):
        """座席レイアウトは維持したままゲームをリセット"""
        self.round = 1
        self.max_rounds = max_rounds
        self.target_players = target_players
        self.confirmed_by_num = {}     # {出席番号: (r, c)}
        self.confirmed_by_seat = {}    # {(r, c): 出席番号}
        self.current_submissions = {}  # {出席番号: (r, c)}
        self.last_round_log = []
        self.is_finished = False

    def get_available_numbers(self):
        """今ラウンドでまだ送信しておらず、確定もしていない出席番号"""
        done = set(self.confirmed_by_num.keys()) | set(self.current_submissions.keys())
        return [n for n in range(1, self.target_players + 1) if n not in done]

    def process_round(self):
        """現在の入力者だけで集計・確定し、次のラウンドへ進める"""
        counts = Counter(self.current_submissions.values())
        logs = []

        for num, seat in sorted(self.current_submissions.items()):
            r, c = seat
            seat_label = f"{r + 1}行目-{c + 1}列目"
            if counts[seat] == 1:
                self.confirmed_by_num[num] = seat
                self.confirmed_by_seat[seat] = num
                logs.append(f"✅ **{num}番**：{seat_label} で確定！")
            else:
                logs.append(f"❌ **{num}番**：{seat_label}（{counts[seat]}人とかぶり）")

        self.last_round_log = logs
        self.current_submissions.clear()

        if len(self.confirmed_by_num) >= self.target_players or self.round >= self.max_rounds:
            self.is_finished = True
        else:
            self.round += 1

@st.cache_resource
def get_game_state():
    return GameState()

state = get_game_state()

# --- 画面の基本設定とスマホ横6列維持用CSS ---
st.set_page_config(page_title="席替えサドンデス", layout="centered")

st.markdown("""
<style>
/* スマホ画面でも横並び（6列）が縦に崩れないように強制維持 */
div[data-testid="stHorizontalBlock"] {
    flex-wrap: nowrap !important;
    gap: 0.25rem !important;
}
div[data-testid="stColumn"] {
    min-width: 0 !important;
    flex: 1 1 0% !important;
}
/* 座席ボタンの余白を詰めてスマホでも押しやすくする */
div.stButton > button {
    padding: 0.25rem 0.1rem !important;
    min-height: 2.6rem !important;
    font-size: 0.9rem !important;
    font-weight: bold !important;
}
.front-bar {
    background-color: #2e7d32;
    color: white;
    text-align: center;
    padding: 6px;
    border-radius: 6px;
    font-weight: bold;
    margin-bottom: 10px;
}
.back-bar {
    background-color: #eceff1;
    color: #455a64;
    text-align: center;
    padding: 4px;
    border-radius: 6px;
    font-size: 0.85rem;
    margin-top: 10px;
}
</style>
""", unsafe_allow_html=True)

if "selected_seat" not in st.session_state:
    st.session_state.selected_seat = None

# --- サイドバー：司会者用メニュー ---
edit_layout_mode = False
with st.sidebar:
    st.header("🔧 司会者用メニュー")
    pwd = st.text_input("管理者パスワード", type="password")

    if pwd == ADMIN_PASSWORD:
        st.success("認証済み")

        # 座席レイアウト編集モードの切り替え
        edit_layout_mode = st.toggle("🪑 座席レイアウトを編集する", value=False)
        st.caption(f"有効な席数：{len(state.active_seats)} 席 / 参加人数：{state.target_players} 人")
        if len(state.active_seats) < state.target_players:
            st.error("⚠️ 有効な席数が参加人数より少ないです！")

        st.divider()

        # 現在の入力状況
        remaining = max(0, state.target_players - len(state.confirmed_by_num))
        st.write(f"**今ラウンドの入力済み：{len(state.current_submissions)} / {remaining} 人**")
        if state.current_submissions:
            submitted_nums = sorted(state.current_submissions.keys())
            st.caption("入力済み：" + "、".join(f"{n}番" for n in submitted_nums))
        else:
            st.caption("まだ誰も入力していません。")

        # 集計して次へ
        if st.button(
            "⚖️ 現在の入力者で集計して次へ",
            type="primary",
            disabled=state.is_finished or len(state.current_submissions) == 0,
            use_container_width=True
        ):
            with state.lock:
                state.process_round()
            st.session_state.selected_seat = None
            st.rerun()

        # 途中終了
        if st.button(
            "🏁 ゲームを終了して最終結果を表示",
            disabled=state.is_finished,
            use_container_width=True
        ):
            with state.lock:
                if state.current_submissions:
                    state.process_round()
                state.is_finished = True
            st.session_state.selected_seat = None
            st.rerun()

        st.divider()
        st.subheader("ゲーム設定・リセット")
        new_players = st.number_input("参加人数（出席番号の上限）", min_value=1, max_value=ROWS * COLS, value=state.target_players)
        new_max_rounds = st.number_input("規定ゲーム数", min_value=1, max_value=20, value=state.max_rounds)

        if st.button("🗑️ 設定を反映してゲームをリセット", use_container_width=True):
            with state.lock:
                state.reset_game(new_max_rounds, new_players)
            st.session_state.selected_seat = None
            st.rerun()

# --- メイン画面 ---
st.title("🪑 席替えアプリ")

# ==========================================
# モード1：司会者用の座席レイアウト編集画面
# ==========================================
if edit_layout_mode:
    st.info("席をタップして **有効（🟢） / 非表示（✕）** を切り替えてください。編集が終わったら左メニューのスイッチをオフにします。")
    st.write(f"現在の有効席数：**{len(state.active_seats)} 席**（参加人数：{state.target_players} 人）")

    col_all1, col_all2 = st.columns(2)
    if col_all1.button("すべて有効にする（42席）", use_container_width=True):
        with state.lock:
            state.active_seats = {(r, c) for r in range(ROWS) for c in range(COLS)}
        st.rerun()
    if col_all2.button("すべて非表示にする", use_container_width=True):
        with state.lock:
            state.active_seats = set()
        st.rerun()

    st.markdown('<div class="front-bar">▲ 前（黒板・教卓） ▲</div>', unsafe_allow_html=True)

    for r in range(ROWS):
        cols = st.columns(COLS)
        for c in range(COLS):
            seat = (r, c)
            is_active = seat in state.active_seats
            label = "🟢" if is_active else "✕"
            btn_type = "primary" if is_active else "secondary"
            if cols[c].button(label, key=f"edit_{r}_{c}", type=btn_type, use_container_width=True):
                with state.lock:
                    if is_active:
                        state.active_seats.discard(seat)
                    else:
                        state.active_seats.add(seat)
                st.rerun()

    st.markdown('<div class="back-bar">▼ 後ろ ▼</div>', unsafe_allow_html=True)

# ==========================================
# モード2：通常のゲーム画面（参加者・結果表示）
# ==========================================
else:
    if st.button("🔄 画面を最新状態に更新"):
        st.rerun()

    # ステータス表示
    col1, col2, col3 = st.columns(3)
    col1.metric("ラウンド", f"{state.round} / {state.max_rounds}")
    col2.metric("確定済み", f"{len(state.confirmed_by_num)} / {state.target_players} 人")
    col3.metric("今ラウンド入力", f"{len(state.current_submissions)} 人")

    st.divider()

    if state.is_finished:
        st.success("🎉 席替え終了！最終的な座席表は以下の通りです。")
    else:
        st.subheader(f"第 {state.round} ラウンド：希望の席をタップ")
        st.caption("⬜：空席（タップして選択） ／ ✓：選択中 ／ 数字：確定済み")

    # 選択中の席がすでに確定または無効になっていたらクリア
    if st.session_state.selected_seat is not None:
        if (st.session_state.selected_seat not in state.active_seats or
                st.session_state.selected_seat in state.confirmed_by_seat):
            st.session_state.selected_seat = None

    # --- 座席表グリッド ---
    st.markdown('<div class="front-bar">▲ 前（黒板・教卓） ▲</div>', unsafe_allow_html=True)

    for r in range(ROWS):
        cols = st.columns(COLS)
        for c in range(COLS):
            seat = (r, c)
            # 非表示の席は空白にする
            if seat not in state.active_seats:
                cols[c].markdown("<div style='height: 2.6rem;'></div>", unsafe_allow_html=True)
            # 確定済みの席は出席番号を表示して押せなくする
            elif seat in state.confirmed_by_seat:
                confirmed_num = state.confirmed_by_seat[seat]
                cols[c].button(f"{confirmed_num}", key=f"seat_{r}_{c}", disabled=True, use_container_width=True)
            # ゲーム終了後の空席
            elif state.is_finished:
                cols[c].button("空", key=f"seat_{r}_{c}", disabled=True, use_container_width=True)
            # 選択可能な空席
            else:
                is_selected = (st.session_state.selected_seat == seat)
                label = "✓" if is_selected else "⬜"
                btn_type = "primary" if is_selected else "secondary"
                if cols[c].button(label, key=f"seat_{r}_{c}", type=btn_type, use_container_width=True):
                    st.session_state.selected_seat = seat
                    st.rerun()

    st.markdown('<div class="back-bar">▼ 後ろ ▼</div>', unsafe_allow_html=True)

    # --- 送信フォーム（ゲーム進行中のみ） ---
    if not state.is_finished:
        st.divider()
        available_nums = state.get_available_numbers()

        if not available_nums:
            st.info("現在、入力できる出席番号がありません（全員送信済み、または確定済みです）。")
        else:
            if st.session_state.selected_seat:
                sr, sc = st.session_state.selected_seat
                st.info(f"選択中の席：**前から {sr + 1}行目・左から {sc + 1}列目**")
            else:
                st.warning("上の座席表から希望の席（⬜）を1つタップしてください。")

            selected_num = st.selectbox(
                "あなたの出席番号を選んでください",
                available_nums,
                format_func=lambda x: f"{x}番"
            )

            if st.button("この席で送信する", type="primary", use_container_width=True):
                seat = st.session_state.selected_seat
                with state.lock:
                    if seat is None:
                        st.error("先に座席表から希望の席をタップしてください。")
                    elif selected_num in state.confirmed_by_num:
                        st.warning(f"{selected_num}番はすでに席が確定しています。")
                    elif selected_num in state.current_submissions:
                        st.warning(f"{selected_num}番は今ラウンドですでに送信済みです。")
                    elif seat in state.confirmed_by_seat or seat not in state.active_seats:
                        st.error("その席はすでに確定しています。画面を更新して別の席を選んでください。")
                    else:
                        state.current_submissions[selected_num] = seat
                        st.session_state.selected_seat = None
                        st.success(f"{selected_num}番の希望を受け付けました！（集計まで秘密です）")
                        st.rerun()

    # --- 直前ラウンドの結果表示 ---
    if state.last_round_log:
        st.divider()
        st.subheader("📢 直前ラウンドの結果")
        for msg in state.last_round_log:
            st.write(msg)