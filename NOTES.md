# 進度日誌、設計決定、待決事項

## 待決事項（需要人類決定）

1. **核心數上限。** SEIREN 的 `hw` QoS 每個 job 最多 16 個邏輯 CPU（= 8 個實體核心 × 2 SMT）、
   32 GB、1 小時、同時 1 running + 2 queued。節點本身是 2 × Xeon Platinum 8352V（72 實體核心）。
   因此 RQ1/RQ2 目前只能做 1, 2, 4, 8（實體核心）與 16（SMT），做不到 CLAUDE.md 7.2 的 32+。
   帳號雖然也掛著 `judge` QoS（144 CPU），但那是給評分系統用的，**沒有使用**。
   若要更大的 p，請使用者向助教申請，或提供其他機器。
   RQ4（用 p ≤ 8 預測更大的 p）在此限制下只剩 p = 16 (SMT) 一個驗證點。
2. **GitHub repo 是公開的**（`NTU-Oyster/…`）。審稿是 double-blind，審稿結束前是否要 push、
   或先把 repo 轉為 private，請決定。目前只在本地 `dev` 分支 commit，未 push。
3. PPoPP2026 模板尚未放入 `paper/template/`（本機 TeX Live 有 `acmart.cls`，可暫用其 sigplan 格式）。
4. 組員分工（camera-ready 才需要）。
5. **第 6 節第 5 項的解讀需要確認。** 照字面（p = 1、同 seed、各自自由搜尋、N = 10^4，根節點平均值差 < 1e-4）
   **不會通過**：100 個狀態中 F32 有 95 個、FIX64 有 89 個超過 1e-4（價值差平均 1.4e-3 / 1.3e-3）。
   對照組：F64 只把每筆收益乘上 (1 + 2^-40)，也有 75 個超過（平均 1.3e-3）；F64 換 seed 是 98 個（平均 2.3e-3）。
   也就是任何極小的擾動都會讓搜尋軌跡分岔，之後的差異是 Monte Carlo 雜訊，不是累加誤差。
   目前測試改成「F64 決定選擇、同一條軌跡同時用各格式累加」，此時 F32 為 8.0e-6、FIX64 為 3.2e-7，通過 1e-4；
   BF16 為 2.7e-1（預期不會通過，只列印）。自由搜尋的數字照樣印出來。
   此改法請使用者同意；在此之前第 5 項視為「以修改後的準則通過」。
   推論：7.3 節「p = 1 比較各格式時只有精度不同」嚴格說是「精度 + 軌跡分岔」，所以 FP64 雜訊底線是必要的。

6. **【最重要，M5 前必須決定】tree-parallel 在原設計下沒有加速。** 見下方「校準結果」。
   每次迭代只要約 130 ns，而每次要對 root 附近的幾條 cache line 做數次原子 RMW，
   thread 數增加只會增加爭用。候選方案（不改 RQ）：
   - A：照原設計做，報告為負面結果（tree-parallel 不 scale；root/PIMC 有 6–7 倍）。
   - B（建議）：把「每個 leaf 的 rollout 數 m」當成新的實驗維度（m = 1, 8, 64；m = 1 就是原設計），
     用來掃描「爭用強度」，看不同格式的同步成本差異如何隨粒度改變。程式已支援（`--playouts`，預設 1）。
   - C：改成更大的樹（節點鍵含公共牌/資訊集）或更貴的 rollout，工程量較大，且會動到 4.2 節設計。
   在決定之前，M5 正式實驗不開跑。
7. **perf 不能用**（`perf_event_paranoid = 4`，一般使用者無權限），7.2 節的 `perf stat` 無法進行；
   除非助教調整，否則該項改為限制。

### 使用者決定（2026-11-25 第二輪）

- 待決 6 → **採方案 B**（m = 1, 8, 64）。待決 5 → **同意**修改後的準則。
- 待決 1（核心數）先不處理；待決 2（公開 repo）不用管；待決 7（perf）之後可能換環境再說。
- 待決 3 → 模板已收到（`paper/template/ppopp-template/`）。注意：它是 **PPoPP 2027** 版，
  預設不印行號且不允許 appendix；課程要求要有行號，論文階段以課程要求為準並再次確認 appendix。
- **一切程式只能透過 srun/sbatch 執行**；執行檔與腳本已加 Slurm 防呆（`src/util/slurm_guard.hpp`、`scripts/guard.sh`）。

## 環境事實（2026-11-25 實測）

- 計算節點：2 socket × 36 core × 2 SMT，Xeon Platinum 8352V，L2 1.25 MB/core，L3 54 MB/socket。
- gcc 15.2.0、cmake 4.2.3、OpenMP 4.5；`perf_event_paranoid = 4`，`perf stat` 可能無法使用（M4 確認）。
- 編譯與量測一律在 SEIREN 上透過 Slurm；本機只編輯與畫圖（SEIREN 沒有 numpy/matplotlib）。

## 量測注意事項（M5 期間發現）

- **BF16 的路徑較短**：m = 1、p = 1 每次迭代約 6.2 次收益更新，F64 系列約 8.2–8.7 次（tree 為每次造訪 2 次更新），
  所以 BF16 p = 1 的「快」是搜尋行為改變造成的混淆。PIMC 同理（約 3.2 次／迭代）。
  因此 speedup 之外另報 `ns_per_visit`（每次節點造訪的時間）作為同步成本比較的單位。
- 這些數字來自 `m1_rep0_b0`（25 個狀態、1 個 seed），只作為指標設計依據，正式數字待全部分片完成。

## 文獻查證（`paper/refs.bib`）

- 清單外的重要相關研究：**Sephton, Cowling, Powley, Whitehouse, Slaven (CEC 2014),
  *Parallelization of Information Set Monte Carlo Tree Search***。比較 leaf/root/tree/tree+virtual loss 於 ISMCTS
  （遊戲 Lords of War），二手來源（MCTS 回顧論文）稱 root parallelization 最有效率。
  → 「平行化 ISMCTS」本身不是新的；新穎點必須限定在**數值格式 × 同步方式 × 爭用強度**。
  只查到摘要與二手摘要，沒有全文，寫 Related Work 時不可引述其細節數字。
- 另查到並加入：Mirsoleimani 2017（lock-free 樹 + virtual loss 的分析）、Schweizer 2015（x86 原子操作成本）。

## 設計決定

- **Hand evaluator 自行撰寫**（`src/game/hand_eval.hpp`），沒有第三方程式碼或查表檔，因此沒有授權問題。
  以每花色 13-bit mask 的位元運算實作；和 C(7,5) 窮舉的慢速版本比對。
- **籌碼單位**是半個 small bet（SB = 1, BB = 2, 下注 2/4）。大盲算 preflop 的第一注。
- **收益正規化**照 4.2 節除以理論最大底池 96（= 每人最多 48 × 2），所以實際值域是 [-0.5, 0.5]。
- **節點池大小上限**：從 preflop 開始的完整 open-loop 下注樹只有 16584 個節點
  （flop 2367、turn 261、river 27；不含對手手牌與公共牌，因為節點鍵只有公開動作序列）。
  10^5 以上的預算會把樹完全展開，所以 (a) 節點池不是記憶體瓶頸，整棵樹放得進 L2；
  (b) 越晚的街、樹越小，所有 thread 的更新集中在越少的節點上，**競爭反而更激烈**。
  這對 RQ1/RQ2 的解讀很重要：「格式越小 → cache 放得下越多節點」這條效應在 HULH 上預期很弱，
  照實報告即可，不改 RQ。

- **UCB1 的父節點次數**用剛讀到的子節點次數總和，不另設共享計數器，root 因此少一個熱點。
- **Virtual loss** 寫進收益欄位（選擇時加 ∓1，回傳時以 r ± 1 一次修正）；visit 在選擇時就加 1。
  序列基準有兩種：`serial_search<VL=true>` 和 tree-parallel p = 1 逐位元相同（測試用）；
  `VL=false` 才是量 speedup 用的純序列基準。
- **節點大小**（sizeof）：F64 系列、FIX64、F64_LOCK 都是 32 B，F32 與 BF16 是 24 B（8 B visit + 3 個 4 B 子索引已佔 20 B；
  F64_LOCK 的鎖剛好放進對齊空隙）。所以格式只造成 25% 的節點大小差異，BF16 不比 F32 小。
- **節點池**：共用一塊 calloc 空間，每個 thread 一次領 64 個節點（bump allocation），CAS 失敗的節點下次重用。

## M5 實驗規模（依校準調整，7.0 節）

- 分片清單：`scripts/worklist.py`，共 155 片，由 `scripts/run_queue.sh` 在 Slurm job 內續跑；
  全部固定在同一個節點（`-w hitoha`），每片的 load average 與 CPU 綁定記在 `results/raw/queue.log`。
  節點無法獨佔（帳號單一 job 上限 16 CPU），同節點若有他人 job 會造成雜訊，以 load average 監看。
- 固定「迭代數」而非「rollout 數」：m 不改變樹更新次數，只改變更新之間的間隔（= 爭用強度）。
- `rollouts_per_s` = 迭代數 × m / 時間。scaling 的 CSV 另加 `playouts, street, updates, lost_expansions` 欄。
- RQ3：參考答案 F64_CAS、p = 1、10^7、seed 100–102；測試 seed 0–2。
  p = 8 的 10^7 因成本只跑 250 個狀態、1 個 seed，其餘為 1000 個狀態、3 個 seed。
  RQ3 的固定迭代數部分只用 m = 1；固定時間部分（1/10/100 ms）涵蓋 m = 1, 8, 64。
- **UCB c = 0.25 定案**：4000 對 duplicate、20000 迭代，c = 0.1/0.5/1.0/2.0 對 c = 0.25 為
  -81 ± 58 / -65 ± 55 / -117 ± 80 / -419 ± 108 mbb/hand（`results/calib_c2.csv`）。
- PIMC 固定 K = 64 個世界（1–16 thread 的倍數）。

## 校準結果（2026-11-25，`results/calib.csv`、`results/calib_c.csv`、`results/diag/`）

- 單執行緒序列：10^6 次迭代約 0.131 s（約 7.6 M iter/s）；此環境、8 個狀態、1 個 seed。
- **tree-parallel 沒有加速**（`results/diag`，m = 1，8 個狀態、1 rep、budget 2×10^5，相對各自 p = 1）：
  p = 8 時 F64_CAS 0.70x、F64_LOCK 0.64x、FIX64 0.86x；root-parallel 6.2x。
  節點對齊到 64 B：F64_CAS 0.82x、FIX64 0.86x、F64_LOCK 0.69x，所以 false sharing 有影響但不是主因。
- 每個 leaf 做 m 次 rollout（總 rollout 數固定 2×10^5）：p = 8 的 F64_CAS 為
  m = 8 1.34x、m = 64 4.56x（對齊 64 B 則 1.57x、4.99x）；m = 64 時 root-parallel 為 6.0x，tree 各格式 4.4–4.6x。
  m = 64 的單次執行只有約 1 ms，這組數字只有 8 個狀態、1 rep，屬診斷等級，不可寫進論文。
- **CAS 重試**（m = 1，F64_CAS 在 10^6，`calib.csv`）：p = 2/4/8/16 約 0.06/0.12/0.19/0.52 次／更新。
- **UCB 常數**：對隨機/always-call/規則型 agent 在 c = 0.02–1.0 的掃描沒有單一最佳值，
  也沒有任何 c 在 4000 對牌局內打贏規則型 agent（-369 ~ -679 mbb/hand）。先用 0.25，正式值在 M5 前定案並記錄。
- **對規則型 agent 落敗不是已知的實作錯誤**：河牌面對下注時 19 個狀態的 call EV 與 990 手精確枚舉相符，
  25 個狀態的 fold EV 精確，高預算 ISMCTS（20000 迭代）對 200 迭代者 +486 ± 113（c = 0.25）mbb/hand，
  對 2000 迭代者 +68 ± 85（未達顯著）；c = 0.5 分別為 +919 ± 141 與 +221 ± 108。
  原因推測為單觀察者 + 均勻對手手牌、沒有依下注歷史做推論。Table 3 會照實呈現。

## 驗證結果

- M2/M3 的測試（`tests/test_search.cpp`）：Leduc 對隨機玩家 +1.568 ± 0.094、對 always-call +1.278 ± 0.044 chips/hand。
- TSan（`TSAN=1 scripts/build.sh`，以 std::thread 取代 OpenMP，因為 libgomp 未插樁）：`test_search` 0 個警告；
  負向對照 `tsan_negative_control`（刻意共享非原子樹）回報 19 個警告，證明偵測有效。
- SEIREN 登入節點的 cgroup 記憶體只有 300 MB，編譯會被 kill，所以編譯也要放進 `srun --mem=16G`。

## 日誌

- 2026-11-25 M1：遊戲規則、evaluator、Leduc、建置腳本與測試（第 6 節 1–2 項）。
- 2026-11-25 M4（部分）：狀態集、bench/quality/match 程式、環境與診斷腳本；正式腳本等待決事項 6。
- 2026-11-25 M2/M3：序列/tree/root/PIMC、五種格式、agents、第 6 節第 3–6 項（第 5 項準則見待決事項 5）。
- 2026-11-26 M5：155 個分片全部完成（job 166926–166951，hitoha，cpus 0-7,72-79），0 失敗。
  `results/raw/queue.log` 記錄每片的節點 load（全節點 144 個邏輯 CPU 的 loadavg，含其他使用者）；
  scaling 分片開始時 load 中位數 4.85、最大 10.57，未見異常值。
- 2026-11-26 M6（部分）：`analyze.py` 產出 `results/summary/`，圖 2–6 已用完整資料重畫。
  初看：F32 在 10^7 出現可量測的精度效應（p = 1 一致率比 F64 低 0.0096，95% CI [-0.018, -0.002]；
  根節點價值誤差約 10 倍）；FIX64 在所有預算與 F64 無差異；BF16 全預算約低 0.14–0.30。
  對打中 PIMC 在 10^5 對隨機玩家只有 +197 mbb/hand（10^4 時 +1194），原因未查，論文照實報告。
- 2026-11-26 M7：`paper/main.tex` 初稿完成，可編譯，正文到第 9 頁，含參考文獻 10 頁；摘要 347 字。
  所有實驗數字經 `\V{key}`（`scripts/make_tex.py` 產生）；PDF 中沒有未定義的值。
  校對時修正一處錯誤敘述：FIX64 並非「永不比 F64_CAS 慢」，單執行緒時慢約 5%（比值 0.95），
  m = 64、2–4 執行緒時慢 1–2%；只有爭用重時（m ≤ 8 的 8 執行緒、或 SMT）才較快。
  模板是 PPoPP 2027，為了課程要求的行號加了 `review` 選項；沒有 appendix（仍待使用者確認是否允許）。
- 2026-11-28 擴充（使用者要求往平行程式優化方向加強 novelty、正文擴到 10 頁）：
  - 文獻調查（5 個子代理 + 自行讀原始碼）：沒找到把 visit 與 value 打包成單一 word 的 MCTS 研究或引擎。
    Leela Zero（commit 3ee6d20）`m_visits` 與 `m_blackevals` 分開，`atomic_add` 是 double CAS 迴圈 = 我們的 F64_CAS；
    KataGo（commit 864d444）`NodeStatsAtomic` 分開欄位，寫入時用每節點 `statsLock` spinlock = 我們的 F64_LOCK。
  - 痛點：熱節點（根的子節點）每次迭代都被所有執行緒寫，每節點每次迭代 3 次 RMW（visits、VL、修正）。
  - 新格式 PACK64：收益 = 整數籌碼 / 96（每葉 m 次 rollout 時 / 96m），所以以 1/(96m) 為單位時是整數。
    word = visits << 38 + Σ(units + bias)，bias = virtual loss 的單位值（96m），每項非負所以低位不會借位；
    每次造訪最多加 2·bias，低位 38 bits 可容納 2^38/(192m) 次造訪（m = 64 時 2.2e7 > 10^7），`tree_search` 執行前檢查。
    一次 `fetch_add` 同時更新兩者（每節點每次迭代 2 次 RMW），一次 load 讀到一致的配對，節點 24 B，總和精確且與順序無關。
  - 寫入合併 PACK64_D<d>B<b>：上 d 層的更新累積在執行緒本地，每 b 次迭代發布一次；選擇時加上自己未發布的量。
    整數加法可結合，所以最終統計量與立即發布完全相同（p = 1 時逐位元相同，已測），只有其他執行緒「看見」的時間延後。
  - 混淆因素：第一版 PACK64 在 rollout 中直接累加整數籌碼，m = 64 時單執行緒快 46%，追查是 rollout 程式碼不同；
    已改成與其他格式完全相同的 rollout，最後才 llrint 成整數，p = 1 差距降為約 4%。
  - 探測（4 狀態 × 1 seed，僅供選參數，不進論文）：m = 64、p = 16 時 D3B64 12.4x（root 10.7x），
    m = 1、p = 8 時 D4B64 3.35x（原本所有共享樹 < 1x）；p = 8、N = 10^5 一致率差異在 1–2 點內。
  - 正式擴充實驗：`worklist.py ext`（155 片，results/raw/ext/），scaling 同時重跑 F64_CAS 與 FIX64 以便同批配對；
    D/B 掃描；p = 1 與 p = 8 決策品質；等時間。主設定選 PACK64、PACK64_D2B16（保守）、PACK64_D4B64（積極）。
- 2026-11-29 擴充結果（156 片全部完成，含 TSan 片：test_search 0 warnings、negative control 19 warnings）：
  - Scaling（N = 10^6，100 狀態 × 5 seeds）：m = 1、p = 8 時 D4B64 4.11x（F64_CAS 0.51x、FIX64 0.63x），
    配對比 F64_CAS 4.92x [4.14, 5.88]；p = 16 6.82x。m = 64、p = 8 時 7.50x（root 7.91x，F64_CAS 4.56x）。
    PACK64 單獨：每次迭代 atomics 12.6 → 8.4，p = 1 比 FIX64 快（m = 1 1.25x），但 p = 4–8 比 FIX64 慢（0.90–0.97），
    只有 p = 16 較快。沒有硬體計數器，無法解釋原因，論文照實寫。
  - 掃描（50 狀態 × 2 seeds）：m = 1、p = 8 時 D = 3 → 4 從 1.11x 跳到 4.26x；B = 1 只有 0.77x，B ≥ 64 持平。
  - 品質：p = 1 時 PACK64 與 F64 無差異（預期）。p = 8 時 D2B16 所有預算 CI 含 0；D4B64 在 10^4/10^5/10^6
    損失 5.9/1.6/1.2 點且顯著（陳舊資訊 + 看不到他人的 virtual loss，10^4 時接近 root 的 6.8 點）。
    PACK64 在 p = 8、10^7（250 狀態、1 seed）-2.4 [-4.8, -0.4]：12 個比較中出現一次偶然排除 0 的機率約 46%，論文照實寫並標註。
  - 等時間：吞吐量提高沒有換成決策品質。m = 1、100 ms 時 D4B64 每秒 39M 次迭代（FIX64 5.3M），一致率差 -0.9 [-2.5, 0.8]；
    m ∈ {1,8} 所有對 FIX64 的配對 CI 都含 0。m = 64、1 ms 時 D4B64 落後 FIX64 10.7 點（每執行緒約 586 次迭代，只發布約 9 次）。
  - 異常檢查：D4B64 在 100 ms（3.9M 次迭代）一致率 0.933，低於其固定 10^6 的 0.945。在 SEIREN 以固定 3.9M 次迭代重跑
    前 250 狀態：D4B64 0.948、F64 0.968（time mode 同狀態 0.928），差 5 個狀態，屬雜訊，排除 time mode bug（scratch 結果未保留）。
  - 程式修正（不影響已跑結果）：time mode 下 budget.iterations = 1，執行前的容量檢查無效；`tree_search` 加上執行後檢查。
    本研究最大迭代數遠低於上限（m = 1：3.9M vs 1.4e9；m = 64：約 0.5M vs 2.2e7）。
  - 分析：`analyze.py` 的 pareto 新增對 FIX64 的配對差（獨立 RNG，主研究 pareto.csv 位元不變，已 cmp 驗證）。
  - 論文：新增 §3.4 方法、RQ5 結果（Fig. 6–7）、setup、discussion、intro 貢獻、摘要與結論改寫。
    為了把正文壓在 10 頁內：Fig. 3（efficiency）、Fig. 7（RQ4 模型圖）與對打表移到附錄（課程規定附錄不限頁數），
    圖高略縮。正文剛好在第 10 頁結束，參考文獻從第 11 頁開始，共 12 頁；無未定義值。
- 2026-11-30 修訂（模擬審稿 W2）：**主實驗與延伸實驗數字不一致的原因已查明**。
  - 現象：m = 1、p = 8、N = 10^6 時 FIX64 主實驗 0.44x、延伸 0.63x；F64_CAS 0.41x → 0.51x。
    但 p = 1 反過來：F64_CAS 0.147 s → 0.189 s（慢 28%）。
  - 排除：同一節點 hitoha、同 CPU 0-7,72-79（兩批 queue.log）；CMakeLists 與編譯參數沒變；
    同狀態同 seed 的 node_count、updates 完全相同（搜尋軌跡相同）；序列基準兩批一樣（9.60M vs 9.54M iter/s）；
    兩批 load average 範圍相近。
  - 定位（同一個 job 內交錯執行，20 狀態 × 1 seed，m = 1，scratch，不進論文）：
    old = b2be13b（主實驗）、ext = bdec3e6（延伸實驗）。F64_CAS p = 1：0.158 / 0.210 s；p = 8：0.288 / 0.241 s，
    在同一 job 中重現，所以不是負載漂移，是程式碼。
  - 二分：(1) 把計數器移到區域變數 → 無變化（推翻「計數器寫入」假設，但修正保留）；
    (2) 只把 combine 深度判斷限定 PACK64 → 無變化；(3) **只把 `select()` 改回舊版 → 完全回到主實驗數字**。
  - 原因：為 PACK64 改寫 `select()` 時，非 PACK64 格式的讀取順序也變了：
    舊版先讀所有子節點 visits、算 log、第二個迴圈才讀 sum；新版同一迴圈連續讀同一節點的 visits 與 sum。
    p = 8 時新版較快（每個子節點的 cache line 只搬一次；舊版在 log 期間 line 可能被他人寫走而要再搬一次）；
    p = 1 時新版慢約 35%（只影響原子型別，序列版不受影響；組語差異看不出單一原因，無 perf 不再追）。
  - 決定：重跑沿用新版 `select()`（RQ5 全部用它；有爭用時較快），所有方案同一執行檔、同一 job、隨機交錯。
    論文附錄用一兩句說明：m = 1 共享樹的速度對 UCB 讀取順序敏感（±30%）。
  - 重跑設計：`worklist.py rerun`，p ∈ {1,2,4,8,16}（比修訂指示的 {1,8,16} 多 2、4，供 Fig. 2 與 USL 同批擬合），
    m ∈ {1, 64}（m = 8 排最後、有時間才跑），N = 10^6，100 狀態 × 5 seeds，`main_bench --shuffle 1`。
    方案：serial、F64_LOCK、F64_CAS、F32_CAS、FIX64、PACK64、D2B16、D4B64、root；m = 1 另加 F32_CAS_A32（§4.2）。
    估計 7.6 小時機器時間。OMP_DISPLAY_AFFINITY 寫入 slurm log。
  - Arm FEAT_LSFE 已查證（Arm 文件 109697, issue 2025_09）：「implements A64 base Atomic floating-point in-memory
    instructions」、「OPTIONAL from Armv9.3」。指令 LDFADD 等（Arm ARM ddi0487 C7.2.223）。
  - 測試卡住（11/30）：新加的對齊測試把 `some_state(seed, street)` 參數寫反成 street 5，產生狀態的迴圈永不結束；
    SEIREN 測試 job 45 分鐘逾時、重跑 queue 因依賴失敗被取消。改正後兩台機器 25597 checks 0 failures，
    `build/main_bench` md5 修正前後相同（未重建）。
  - 叢集不允許 `--exclusive`（hw QoS 每 job 16 CPU）→ Limitations (9)。
  - queue.sbatch 改成剩餘分片時自動再送出自己（同節點、沒有排隊中的後繼才送），8 小時的清單不需人工接續。
  - microbenchmark 第一版有錯：共享變數跨 run 沒有歸零，float 和累積到 2^22 後 x + 0.25 == x，CAS 寫回相同值永不失敗，
    cas_f32 失敗率變 0。已改成每個 run 歸零，舊結果移到 `results/raw/rerun/discarded/`，不使用。
    其他操作不受影響的初步觀察：有 100–1500 ns 私有工作、p ≤ 8 時五種操作成本相同（約一次 cache line 轉移）；
    lock > CAS > fetch_add 只在高爭用（無工作或 SMT）出現；faa2 在飽和時約為 faa 的 2 倍，有工作時幾乎相同
    （第二次 RMW 打在已持有的 line 上）→ 解釋 PACK64 在搜尋中省下的是本來就便宜的那次 RMW。
  - 深度分布（`depth_profile`，50 狀態 × seed 1000，m = 1、p = 8、N = 10^6，D = 0 的樹）：
    前 4 層佔 82% 更新，但逐層平滑下降；決定性的是「最熱的未緩衝節點」被多少比例的迭代更新：
    D = 2 → 54%、D = 3 → 33%、D = 4 → 11%、D = 5 → 0.6%；同批時間中位數 0.149 / 0.109 / 0.046 / 0.028 s。
  - 系上工作站（論文只寫「a shared two-socket workstation」，主機名與帳號不進 repo）：2 × 8352V、144 邏輯 CPU、
    gcc 16.2.1、perf_event_paranoid = 2（可用 perf）。測試 25597 checks 0 failures。
    試跑（1 狀態）：每 (state, seed) 15–17 s → 50 × 3 × m∈{1,64,8} 約 2 小時；綁定已用 OMP_DISPLAY_AFFINITY 確認
    （≤ 36 只在 socket 0 每核一 thread；72 為兩 socket 每核一 thread）。
    perf 事件：ocr.demand_rfo.l3_hit.snoop_hitm、mem_load_l3_hit_retired.xsnp_fwd、mem_load_l3_miss_retired.remote_hitm、
    l2_rqsts.rfo_miss（4 個通用計數器，SMT 下不需 multiplexing，已確認 100%）。試跑 36 threads：F64_CAS IPC 0.035、
    196 萬次 RFO HITM；PACK64+C(4,64) 29 萬次。正式批次排在 00:30 起（每批 ≤ 1 小時、間隔 10 分鐘、開始前檢查 load），
    microbenchmark 04:30。

## 2026-11-30 夜：重跑完成、論文改寫第一輪
- 叢集交錯重跑完成（60 shards，m = 1/8/64 × 5 seeds × 100 狀態；10 種方案含 F32_CAS_A32），microbenchmark 已用修正版重跑。
- 論文的速度數字全部改用重跑資料（`r` 前綴 macro，`make_tex.py: rerun_values`）；舊 Fig. 8（PACK64/combining 速度）併入 Fig. 2。
  BF16 與 PIMC 沒重跑，只在文中以「earlier runs」引用其對自身序列基準的數字。Table 3 改為 `generated/tab_ratios.tex`，四組比較皆含 m = 1/8/64。
- F32 對齊（32 B）：8 threads 時比 packed F32 快 1.08×，與 F64_CAS 相同（1.00），p = 1 無差 → 保留「跨 cache line」解釋，改為有實驗支持。
- USL（σ, κ ≥ 0，p ∈ {1,2,4}）：21 個擬合中 19 個 κ = 0；m = 1 無 combining 的格式 σ > 1（吞吐量上限低於單執行緒）。
  p = 8 平均誤差 10%（Amdahl 12%），p = 16（SMT）兩者約 35%。Gunther 2007（Springer, doi 10.1007/978-3-540-31010-5）已查證。
- TOST（±1 點，事後選定，論文中明說）：FIX64 在 p = 1 的 1e6、1e7 與 p = 8 的 1e6 等價；1e4/1e5 區間比邊界寬。
  Holm（12 個 8-thread 比較）：只剩 C(4,64) @ 1e4 顯著；先前寫的「1e5、1e6 亦顯著」改為「名目顯著、校正後不顯著」。
- 深度分布（`depth_summary.py`）：先前 NOTES 的 54/33/11/0.6% 是手算、定義不一致；改用腳本定義
  （D = 0 樹中第 D+1 層最熱節點的訪問比例，狀態中位數）：D = 3 → 30.9%、D = 4 → 1.3%；每迭代共享更新 1.01 → 0.25。
- select() 讀取順序診斷資料移入 `results/raw/diag_select/`（onepass = 論文程式碼、twopass = 舊讀法），`diag_select.py` 產生摘要：
  F64_CAS p = 8 快 25%、p = 1 慢 35%。論文附錄 B 說明。
- 工作站 microbenchmark（22:35，負載 0.18 的主機）完成。250 ns work 在 1–4 threads 得到負的 overhead（spin 校準與量測迴圈不一致），
  圖與文字只用 0 ns work 的工作站數據。
- 工作站排程提前：scaling/perf 批次 23:00 開始（使用者同意提早）。
- 工作站 top/uptime 快照含登入名稱：每次 rsync 後先跑 `scripts/scrub_ws.sh`（名稱由環境變數給，不寫進 repo）再 commit。
- 頁數：Fig. 4（重試次數）與 Fig. 9（combining 參數）移到附錄；目前正文結束於第 10 頁中段，留約半頁給工作站小節。

## 2026-12-01 凌晨：工作站 scaling 完成、論文第二輪

- 夜間批次 23:00–01:58 在一台負載最輕的工作站完成（m=1、perf、m=64、m=8；50 狀態 × 3 seed，
  p = 1,2,4,8,16,24,36 綁 socket 0 的核心與記憶體，p = 72 spread 兩個 socket 各一 thread/核心）。
  每批前後負載記在 `results/env/workstation/`；結束時無殘留 process。資料拉回後先跑 `scrub_ws.sh`。
- 分析：`analyze.py`（ws_ 前綴，另寫 `results/workstation/scaling.csv`）、`plot_ws.py`（fig_ws，虛線為 socket 邊界）、
  `fit_usl.py ws_ 1,2,4,8 16,24,36,72 fig_usl_ws`、`perf_summary.py`、`make_tex.py`。
- 主要結果：
  - m=1 沒有任何未 combining 的共享樹超過序列版（PACK64 在 36 threads 最高 0.98×）；F64-CAS/FIX64 時間比
    36 threads 1.36、72 threads 1.44；m=64 時也不再縮小（72 threads 1.47）。
  - 未 combining 的格式在 24–36 threads 後停止成長，72 的中位數都比 36 低；combining 與 root 跨 socket 仍成長。
  - perf（m=1，36 threads）：F64-CAS IPC 0.056、每迭代 25k cycles（序列 650）；FIX64 的 RFO-HITM/迭代反而比 CAS 多
    （5.1 vs 3.3）但 cycles 較少（16k）；combining 降到 1.57。72 threads 約每迭代 1 次 remote HITM（combining 0.24）。
  - root 在工作站 8 threads 只有 4.3×（叢集 7.5×），但 user-mode cycles/迭代只從 652 增到 770，
    損失在未計數的部分（kernel 時間、頻率或其他使用者），未拆解，論文照實寫。
  - USL 用 1–8 threads 擬合，預測 16/36/72 的平均誤差 14/39/64%（Amdahl 21/47/74%）。
- 論文：新增 §5.6 Two sockets（Fig. 5）、附錄 fig_usl_ws；RQ4 末段改寫；abstract 加一句；
  為了把正文壓回 10 頁，縮小 Fig 2/4/6 高度，並精簡 RQ1 PIMC、F32 對齊、FP32 混淆矩陣句、討論與 Limitations、結論。
  正文剛好結束在第 10 頁，References 從第 11 頁開始。PDF 中的 "1.47×" 是新的 m=64、72 threads 比值，不是舊數字。

## 2026-12-01：第二輪修訂（程式版本一致性）

- 盤點結果見 `results/provenance.md`。commit X = `ff67f02`（11-28 22:28，select() 改為一次讀取）。
  修改前：`raw/scaling`（BF16、PIMC 數字）、`raw/quality`（p=8 品質、等時間）、`raw/match`。
  修改後但非 Fig. 2 執行檔：`raw/ext`（PACK64 品質、等時間、sweep）。
  p=1 的決策與數值不受讀取順序影響（單 thread 讀到相同值），由 `rerun_v2/check` 逐位元驗證。
- 重跑用叢集 `build/`（11-30 13:07 建置，即交錯重跑的執行檔，不重新編譯），結果寫到 `results/rerun_v2/`，
  佇列紀錄 `results/rerun_v2/queue.log`，env 紀錄加上執行檔 md5。
- 試跑（每項 4 個狀態，job 167104，186 s）推估全量：等時間 1.0 h、8 threads 品質（10 種方案同一程序）2.7 h、
  sweep 0.2 h、BF16/PIMC scaling 1.9 h、檢查與時脈量測數分鐘，合計約 5.9 h，凍結前可全部完成。
- 分析：`common.V2` 偵測到 `rerun_v2/quality/p8_*` 即改用新資料；`PM_V1=1` 可重現第一版（已驗證 values.tex 完全相同）。
  舊值快照在 `results/rerun_v2/values_v1.tex` 與 `summary_v1/`，`scripts/compare_v2.py` 產生 `compare.md`。
- 工作站 root 異常（§3）：`scripts/run_ws_clock.sh`（task-clock、context switches、migrations、page faults、cycles:u）。
- p=1 檢查（job 167105 開頭）：`check/p1_N100000_b0`（4 格式 × 250 狀態 × 3 seed = 3000 列）與
  `check/ext_p1_N100000_b0`（PACK64，750 列）和舊資料逐欄位完全相同 → p=1 結果與參考答案沿用。
- 工作站 root 異常（12-01 10:41，ws 負載 0.01→1.7）：序列版 3.45 GHz，root 8 threads 每核 2.45 GHz、36 threads 2.20 GHz；
  CPU 使用率 0.89（p8）、~1.0（p36）；以 cycles 計的 speedup 7.07（p8，m=1），wall 4.42。
  4.42 ≈ 7.07 × (2.45/3.45) × 0.89 → 主因是 turbo 時脈差異 (a)。context-switches:u 在 paranoid=2 下讀數為 0，不可用。
  白天量到的 4.42 與夜間 4.32 接近，不支持「其他使用者搶佔」(b)。叢集側另以 /proc/cpuinfo 取樣時脈（`with_mhz.sh`）。
- 重跑完成（12-01 16:39 CST，job 167105–167109 一條鏈）：147 個分片、6.0 h、0 失敗；8 份 env 紀錄的 md5 全相同。
  `compare.md`：論文引用的 190 個數字中 44 個改變。結論的變化：
  - **等時間 FIX64 vs root（m=64）**：10 ms 由 +3.4 [1.0, 5.9]（顯著）變 +0.7 [−1.6, 3.0]（不顯著）；100 ms −1.3（不顯著）；
    只有 1 ms 顯著（+5.9 [3.2, 8.4]，F64-CAS +2.9）。→「m=64 時共用樹勝」改為「只有迭代昂貴且期限短（1 ms）時勝」，
    摘要、§5.3、討論 "When to share a tree"、結論都已改寫。m=1 root 最佳不變。
  - **合併在等時間無收益**：大致成立。18 個 combining 對 FIX64 區間中 1 個為正（C(2,16)、m=8、100 ms、+1.7 [0.2, 3.2]，未校正），
    負的都在 1 ms 或 C(4,64) m=64；原句「m∈{1,8} 全部含 0」不再成立，已改寫。原句「m=64 10 ms 所有共用樹勝 root 3.5–4.4 點」刪除。
  - **RQ3 8 threads**：FP32 在 1e7 由 −3.6 [−6.4, −0.8] 變 −2.4 [−5.6, 0.8]（區間含 0，250 狀態）；p=1 的結論不變，論文註明。
    FIX64 p=8 1e4 差 +1.1（原寫「低於一點」改為「約一點以下」）。TOST 結論不變（1e6、1e7 p=1 與 1e6 p=8 等價）。
  - **Holm**：顯著由 1 個變 2 個（C(4,64) 在 1e4 −4.7 與 1e5 −1.9）；PACK64 1e7 由 −2.4 變 +1.6，區間含 0。損失隨預算遞減，與機制吻合。
  - **sweep**：1.11/4.26/0.77× → 1.17/4.33/0.84×，結論不變。
  - **BF16/PIMC 放回 Fig. 2**：與 serial、F64-CAS 交錯；其 F64-CAS 中位數與主重跑差 ≤ 2%（`v2sdev`）。
- 叢集時脈（rerun_v2/clock，/proc/cpuinfo 每 0.2 s）：root 8 threads 時 8 核維持 3.39 GHz（m=1）/3.47（m=64），序列版 3.50；
  使用率 ~1.0；speedup 7.09/7.35。→ 工作站 4.32× 的主因是負載升高時降頻（turbo），叢集配置不降頻。寫入 §5.6 與 Limitations (9)。
- 附錄 B 改寫：計時結果與多執行緒品質全部是最終版程式；p=1 品質、參考答案、對打是第一版，但 3750 筆逐位元相同（`chkrows`/`chkdiff`）。
- 摘要縮為 5 個關鍵數字（8 核與 72 核的 FIX64/CAS 比、FP32 1e7、root 8 核 speedup、combining speedup），270 字（原 290）。

## 2026-12-01 晚：第三輪修訂（等時間 3 seeds + Holm）

- 等時間補 seed 1、2（`worklist.py v2seeds`，72 分片，同一執行檔與設定，所有方案交錯；job 167112，
  12-01 17:48–19:40 CST，0 失敗），檔名 `rerun_v2/timed/t{t}_m{m}_s{seed}_b{b}.csv`。
- 修正：`common.timed()` 的 glob `t*.csv` 也吃到試跑檔 `trial_t*.csv`（狀態 0–3 重複），改為 `t0*.csv`。
- 分析：每個狀態先平均 3 個 seed，再對狀態 bootstrap 配對差（B = 20000，雙尾百分位 p 值），
  兩組 Holm（`summary/holm_time.csv`）：§5.3 = FIX64、F64-CAS 對 root × 9 格（18）；§5.5 = C(2,16)、C(4,64) 對 FIX64 × 9 格（18）。
- 結果與結論：
  - §5.3：12/18 顯著，10 個 root 較好（m=1 全部；m=8 的 10、100 ms），2 個共用樹較好：m=64、1 ms
    FIX64 +6.2 [4.3, 8.1]、F64-CAS +5.0 [2.9, 7.0]（單 seed 時 F64-CAS +2.9 校正後不顯著，現在顯著）。
    m=64 10 ms FIX64 +1.9 [0.3, 3.4] 未校正區間不含 0，但 Holm 後 p=0.09 → 不顯著；100 ms 無差異。
    **結論「共用樹只在迭代昂貴且期限短時勝出」不變，且更穩固**（兩種格式都顯著）。
  - §5.5：4/18 顯著，全部為負（C(2,16) 與 C(4,64) 的 m=64 1 ms；C(4,64) 的 m=8 1 ms、m=64 10 ms）；
    單 seed 時唯一的正區間（C(2,16) m=8 100 ms +1.6）在 3 seeds 下為 +0.7 [−0.1, 1.5]，不顯著。
    **結論「合併在等時間不划算」不變。**
- 論文：§5.3、§5.5 改用 Holm 結果（`htn`/`htsig`/`htpos`/`htneg`/`hth` 巨集），setup 與 Fig. 4 說明改 3 seeds，
  Limitations (6) 刪除 "the equal-time runs one seed"；Discussion 加 "significantly"；為維持 10 頁精簡 Discussion 數句。
  Intro 貢獻 2/3、RQ3、摘要與結論的 FP32 敘述依第三輪指示改寫（1 thread 才在 1e7 失準；8 threads 只在 1e6 等價）。
