# 出力プロンプトのテンプレート

## 目次

1. 書き方のルール
2. 骨組み（英語）
3. 実装ツールに合わせた調整
4. 3D / WebGL の必須項目
5. 品質ゲート

---

## 1. 書き方のルール

実装AIは、書かれていないことを「よくある見た目」で埋める。ポートフォリオが量産品に見える原因の多くはそこにある。だから、見える要素と動きのすべてに値を書く。

- **見える要素ごとに**: 位置、大きさ、色（hex か rgba）、書体（ファミリー、ウェイト、サイズ、行間、字間）、重なり順。
- **動きごとに**: トリガー、変化するプロパティの始点と終点、時間、遅延、easing（cubic-bezier の値）、繰り返し。複数の要素が順番に動くなら表にする。
- **基準を決める**: デザインフレーム（例: 1440×900）と単位（例: `--u`）を最初に定義し、以降の数値はすべてその単位で書く。数値が画面サイズでどう変わるかを1か所で決めておくと、再現性が上がる。
- **文言は一字一句**: 見出し、本文、ボタン、alt、メタ情報まで実際の文章を書く。lorem ipsum やプレースホルダーは使わない。
- **素材は実在のパスかURL**: 外部URLは 200 を確認済みのものだけ。ローカルファイルはパスとサイズを書く。切り抜きや配置の計算方法も書く。
- **曖昧語を使わない**: modern、clean、sleek、smooth、subtle、nice、premium、elegant、beautiful などは、数値で言い換えるか、数値を添える。雰囲気を伝える一文は冒頭の概要だけに許す。
- **禁止事項を書く**: 実装AIが勝手に足しがちなもの（グラデーション、影、角丸、絵文字、追加のセクション、汎用的なストック写真、ダークモードの切り替えなど）で、今回不要なものは「Do not …」と明記する。
- **確認できる形で締める**: 受け入れチェックリストは、指定の画面サイズで測れば合否が分かる文にする。
- **推測で埋めた値は残さない**: 決まっていない値があれば書く前にユーザーへ確認する。どうしても残るなら、Claude の推奨値を書いた上で brief.md に「Claude の推奨（未確認）」と記録する。

## 2. 骨組み（英語）

サイトに不要な節は削り、必要な節は増やしてよい。節の順番は、実装AIが上から順に作れる順にする（土台 → 全体の仕組み → 各セクション → 横断的な振る舞い → 確認）。

```markdown
# <Name> — <one-line description>: exact build prompt

<4–6 sentences: what the site is, who it's for, the overall experience in concrete
terms (what you see first, what moves, what the signature moment is), the stack, and
"Everything must match the measurements below exactly.">

## 1. Stack and delivery
- Framework / build tool / language, with exact versions of every dependency.
- File structure (tree), where assets live, how to run locally.
- What is NOT allowed (other UI libraries, CSS frameworks, etc.).

## 2. Assets
| ID | What it is | Source (URL or local path) | Format and size | Used in |
Crop / sprite rules, image optimisation rules, attribution requirements.

## 3. Fonts
| Family | Weight | Used for | Source |
Loading method (self-hosted WOFF2 / Google Fonts link), font-display, fallback stack.

## 4. Design tokens
- Colours: | Token | Hex | Role |
- Type scale: | Token | Family | Weight | Size | Line-height | Letter-spacing | Used for |
- Spacing scale, radii, borders, shadows (or "none").
- Z-index map for every layer.
- Motion tokens: | Token | Duration | Easing (cubic-bezier) | Used for |

## 5. Layout and scaling system
Design frame, unit definitions (with formulas), grid (columns, gutters, margins),
breakpoints, how the frame is fitted to the viewport.

## 6. Page structure
Pages and routes, DOM outline per page (landmarks, section order, IDs).

## 7. Section: <name>   (repeat for every section)
### 7.1 Layout
Every element with position, size, typography, colour — tables where there are many.
### 7.2 Content
All copy verbatim.
### 7.3 States
Hover, focus, active, loading, empty.
### 7.4 Motion
Entrance, idle, interaction, exit — tables with trigger / property / from → to /
duration / delay / easing.

## 8. Global motion
Opening sequence (table), scroll behaviour (smooth scroll settings, triggers with
start/end positions), page transitions (measured curves if any), cursor.

## 9. 3D scene   (only if used)
Model files, camera, lights, materials, renderer settings, post-processing,
interaction mapping, loading behaviour, fallback.

## 10. Interactions and controls
Every input: click, keyboard, swipe/drag, scroll — and what each does.
Debounce / lock rules (e.g. "clicks during a transition are ignored").

## 11. Responsive
Per breakpoint: what changes (sizes, layout, hidden elements, alternative visuals).
Explicit statement that nothing scrolls sideways at any size.

## 12. Accessibility and reduced motion
Contrast, focus styles, alt text, ARIA labels, keyboard order,
exactly what happens under prefers-reduced-motion.

## 13. Performance
Budgets (LCP, total weight, model size), lazy-loading rules, preloading rules.

## 14. SEO and meta
Title, description, OGP image, favicon, lang.

## 15. Do not
Bullet list of things the implementer must not add or change.

## 16. Acceptance checklist
Measurable statements at named viewports (e.g. "At 1440 × 900 the hero name is 168 px
tall with its baseline at y 612").
```

## 3. 実装ツールに合わせた調整

| ツール | 調整 |
|---|---|
| Claude Code、Cursor など（ファイルを直接作れるエージェント） | ファイル構成、実行方法、確認手順まで書ける。長いプロンプトでも問題ない。ページ数が多い場合は「Build in this order」の節を足し、段階ごとに確認させる |
| v0、Bolt、Lovable など（ブラウザのビルダー） | React + Tailwind を前提にする。1回のプロンプトが長すぎると落ちやすいので、全体の土台（トークン、レイアウト、ナビ）と、各セクションの追加プロンプトに分けて出す |
| 単一HTML指定 | Blendy と同じく、インラインのCSSとJS、外部依存なし（CDNを使う場合はバージョン固定）と書く |

## 4. 3D / WebGL の必須項目

3D があるプロンプトでは、次を必ず書く。書かないと、実装AIは「毎フレーム全部描き直す、重い作り」にしがちで、ライブラリの既定値に流されて見た目もずれる。

- **素材への依存を冒頭で宣言する。** 例:「All 3D models … are already made and listed in §2. Load them; do not model anything yourself.」。あわせて、素材フォルダからどこへコピーするかも書く。プロンプトだけを渡されると、AI は簡素な代用品を作ってしまう。
- **座標系を書く。** 単位はメートル、Y が上、正面は +Z、接地面の高さを書く。各モデルのワールド座標、ノード名、寸法（`inventory.py` の出力）も書く。動きの基準になる点（注ぎ口の先、ゲージの中心など）はワールド座標で表にする。
- **レンダラーの設定を明示する。** R3F の `<Canvas>` は既定値が違う（トーンマッピングが ACES になる）ので、`gl={{ toneMapping, toneMappingExposure, outputColorSpace }}`、`shadows={{ type }}`、`dpr` をすべて書く。HDRI、ライト（色・強さ・位置・影の設定）、AO も数値で書く。値はビューワーで承認されたものと同じにする。
- **性能の決まりを書く。**
  - オンデマンド描画（`frameloop="demand"` と GSAP の `onUpdate` から `invalidate()`）。終わった工程で待機中は描画0フレーム。
  - 影は焼き込み（`shadowMap.autoUpdate = false`）、物が動くときだけ更新する。
  - dpr の上限は 1.5、影のマップは 2048 / モバイルは 1024。
  - ガラスがあれば `transmissionResolutionScale = 0.5`。
  - AO は半分の解像度で、カメラ移動中は止める。
  - 重いときに自動で画質を下げる条件（例: 平均 20ms 超が 2 秒続いたら）。
  - 初回の転送量の上限、遅延読み込みするもの。
- **受け入れチェックリストに入れる。** 「待機中は描画0フレーム（Performance パネルで確認）」と「指定のカメラで撮ったときに主役がどこに来るか」。

## 5. 品質ゲート

書き終えたら一つずつ確認する。満たせない項目は、直すかユーザーに確認する。

- [ ] 冒頭の概要だけ読んで、サイトの第一印象とシグネチャーの瞬間が想像できる
- [ ] 見える要素すべてに、位置・大きさ・色・書体が書いてある
- [ ] 動きすべてに、トリガー・始点と終点・時間・遅延・cubic-bezier の easing が書いてある
- [ ] 文言がすべて実際の文章になっている（プレースホルダーなし）
- [ ] 素材がすべて実在のURLかパスで、外部URLは 200 を確認済み
- [ ] フォントの入手先とウェイトが書いてある
- [ ] ブレークポイントごとの変化が書いてあり、横スクロールが出ないと明記してある
- [ ] reduced motion のときの振る舞いが具体的に書いてある
- [ ] 実装AIが足しがちな不要な要素を「Do not」で禁止してある
- [ ] 受け入れチェックリストが、指定の画面サイズで測れる文になっている
- [ ] 曖昧語が数値なしで残っていない（`scripts/lint_prompt.py` で確認）
- [ ] brief.md の決定事項と矛盾がない（上書きされた決定は新しい方に従っている）
- [ ] 3D があるなら §4 の項目がすべて入っていて、ノード名と寸法は inventory の出力と一致している
- [ ] 日本語の文言に誤字がない（題材の重要語を grep で確認した）
