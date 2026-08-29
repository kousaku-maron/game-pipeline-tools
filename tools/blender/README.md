# Blender Tools

Blender上のモデルを処理する、Workflow非依存のCLIを管理します。各Shell Scriptが入力検証と
Blender起動を担当し、同名のPython ScriptがBlender内部の処理を担当します。

## Bake Root Motion

identity-transform Armatureで、明示したActionのMotion bone水平移動をRoot Motion化します。
`Root -> Hips`の分離型に加えて、`--root-bone pelvis --motion-bone pelvis`のような単一Root型も
扱えます。元のBlendは上書きせず、保存前に全Action・全frame・全boneの姿勢を検証します。

```bash
/path/to/game-pipeline-tools/tools/blender/scripts/bake_root_motion.sh \
  --source-blend /path/to/normalized.blend \
  --output-blend /path/to/root_motion.blend \
  --root-motion-action action_001 \
  --root-motion-action action_002 \
  --in-place-action idle
```

Blend内の全Actionを`--root-motion-action`か`--in-place-action`へ1回だけ分類します。縦移動と
回転はauthored boneへ残し、Motion boneからRoot yawを推測しません。Rootと並列の武器chain
などはRoot配下へ移し、元の姿勢を補償します。

## Render Model Turnaround

現在のSceneで表示・描画されているMeshを、同一縮尺の正投影で4方向からRenderします。
元のBlendは保存・変更しません。

```bash
/path/to/game-pipeline-tools/tools/blender/scripts/render_model_turnaround.sh \
  --source-blend /path/to/model.blend \
  --output-dir /path/to/turnaround \
  --front-axis=-Y \
  --up-axis=+Z
```

生成物：

```text
front.png
left.png
back.png
right.png
model_4view_2x2.png
```

主なOption：

- `--resolution PIXELS`: 各方向の縦横解像度。既定値は`2048`
- `--padding RATIO`: モデル外周の余白。既定値は`0.12`
- `--object NAME`: 対象Meshを指定。複数回指定可能
- `--collection NAME`: 対象Collectionを指定。複数回指定可能
- `--exclude-object NAME`: 除外するMeshを指定。複数回指定可能
- `--overwrite`: 既存の生成画像5点だけを置き換える
- `--blender FILE`: Blender実行ファイルを明示する

正面軸と上方向は直交している必要があります。軸には`+X`、`-X`、`+Y`、`-Y`、`+Z`、
`-Z`を指定できます。

## Export Model GLB

Blend内のモデルを、Animationを含まないゲーム向けGLBとしてExportします。

```bash
/path/to/game-pipeline-tools/tools/blender/scripts/export_model_glb.sh \
  --source-blend /path/to/model.blend \
  --output-glb /path/to/model.glb
```

既存GLBを置き換える場合だけ`--overwrite`を指定してください。元のBlendは変更しません。
