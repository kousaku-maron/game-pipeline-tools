# Part Geometry Turnaround 4-view Prompt

承認済みの全身コーデGeometryマスターから、Hunyuan3DやTripoなどのShape生成へ入力する対象部品
だけのGeometry 4面図を作成します。色と表面質感は後工程のMaterial Lookへ分離します。
[Part Specification Template](part_spec.template.md)を記入し、
[Codex Part Turnaround Entry Point](codex_part_turnaround.md)と一緒にCodexへ渡します。

```text
【目的】

画像1の承認済み全身コーデGeometryマスターから、指定した衣装部品だけを取り出し、
Image-to-3D Shape生成用の部品単体Geometry 4面図を作成してください。


【対象部品】

部品名：
{例：キャラクター左側の肩当て、胸当て、ロングコート、左ブーツ}

含める範囲：
{部品に含める板、布、ベルト、留め具、装飾}

除外する範囲：
{別部品として扱うもの}


【Geometry Designの維持】

- 画像1にある対象部品のSilhouette、寸法比、曲率、厚みを維持する
- 主要な面、Layer、開口、縁、接続部を維持する
- 新しい装飾や別の部品を追加しない
- 画像1で見えない内側と背面は、既存Designから矛盾なく保守的に補完する
- 4方向すべてで同一の物理的な部品として成立させる


【形状】

- 素体を非表示にする
- 対象外の衣装、髪、装備、小物をすべて非表示にする
- 装着時の形を保った、内部が空のWearable Shellとして表現する
- 身体の表面を部品へ混ぜない
- 表裏、開口部、縁、厚み、接続部を明確にする
- 接続先のない浮遊Geometryを追加しない
- Soft garmentは風になびかせず、基準ポーズで自然に垂れた形を維持する


【Shape生成向けDetail整理】

- 最優先：Silhouette、全体比率、主要な面、Layer、曲率、厚み、大きな開口、接続部
- 必須でない小孔、小Rivet、浅い溝、細い縫い目、刻印、傷は省略する
- 必須のSlitや孔は、数を減らし、十分に大きく、均等で、深さが読める単純形状にする
- 薄い板厚や暗い内部が不安定なら、外形を変えない範囲で厚く・明瞭にする
- 4方向で対応できないDetailは描かず、BlenderのBoolean、Array、NormalまたはTexture工程へ延期する
- Surface Noiseを立体Detailとして描かない


【4面図の配置】

- 左上：正面
- 右上：部品の左側面
- 左下：背面
- 右下：部品の右側面

すべて正投影、同一縮尺、同一中心位置で表示してください。

- Front / Left / Back / Rightは0度、90度、180度、270度の厳密な正投影
- 3/4 View、Perspective、Foreshortening、Tiltを使用しない
- 4方向で高さ、幅、接地しない基準線、余白を揃える


【出力条件】

- 正方形の2×2構成
- 対象部品全体を切らずに表示する
- 対象部品全面を単一の明るいNeutral Gray Matte Clay Materialで表示
- 無地の白またはごく明るいNeutral Gray背景
- Soft Diffuse Lightingとごく弱いAmbient Occlusionだけを使用
- 金属、革、布などの色分け、Metallic、Gloss、強いHighlight、Cast Shadowなし
- 傷、汚れ、錆、Edge Wear、柄、印刷、布目、Surface Textureなし
- 文字、ラベル、矢印、枠線、寸法線、ロゴ、透かしなし
- 人物、Mannequin、身体、他の衣装、床、風景なし
- Perspective、誇張、動き、被写界深度なし

この出力はGeometry Referenceです。Material Look Referenceや完成Renderとして仕上げないでください。
```
