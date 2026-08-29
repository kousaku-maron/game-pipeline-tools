# Image Tools

画像生成Toolや特定Workflowへ依存しない、Raster画像用のCLIを管理します。

## Split Turnaround 2x2

次の配置を持つ正方形の2×2 PNGを、Hunyuan3DやTripoなどのMulti-view Shape生成へ方向別に渡せる
4枚のPNGへLosslessで分割します。画像生成や補間は行いません。

```text
+-------+-------+
| Front | Left  |
+-------+-------+
| Back  | Right |
+-------+-------+
```

```bash
/path/to/game-pipeline-tools/tools/image/scripts/split_turnaround_2x2.sh \
  --input /path/to/part_turnaround_4view.png \
  --output-dir /path/to/tripo_views
```

生成物：

```text
front.png
left.png
back.png
right.png
```

主なOption：

- `--min-view-size PIXELS`: 各方向の最小幅・高さ。既定値は`256`
- `--overwrite`: 既存の上記4ファイルだけを置き換える

入力は正方形かつ幅・高さが偶数である必要があります。各Quadrantは同じPixel数で切り出され、
Resize、再圧縮によるLossy変換、背景除去は行いません。

Shell WrapperはPillowを利用できる`python3`を優先します。見つからず`uv`が利用可能な場合は、
Project環境を変更せず一時実行環境でPillowを解決します。Pythonを明示する場合は、Pillowが入った
実行ファイルを`IMAGE_TOOL_PYTHON`へ指定してください。

```bash
IMAGE_TOOL_PYTHON=/path/to/python3 \
  /path/to/game-pipeline-tools/tools/image/scripts/split_turnaround_2x2.sh \
  --input /path/to/part_turnaround_4view.png \
  --output-dir /path/to/tripo_views
```

各Shape生成Toolでは、Web UIの入力欄表示順に依存せず、各Filenameを同名の方向へ割り当てて
ください。Tripo APIの位置指定順は`front`、`left`、`back`、`right`です。

- [Tripo Multiview to Model](https://platform.tripo3d.ai/docs/generation)
