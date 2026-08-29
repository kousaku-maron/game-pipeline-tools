# Cascadeur Tools

Cascadeur Sceneを処理する、Workflow非依存のCLIを管理します。入力Sceneは明示した完全パスで
照合し、Toolが`.casc`を保存することはありません。

## Export Animation FBX

現在の`.casc`からJoint Animationだけを、binary・Y-up・baked AnimationのFBXとして
Exportします。

```bash
python3 /path/to/game-pipeline-tools/tools/cascadeur/scripts/export_animation_fbx.py \
  --source-casc /path/to/action.casc \
  --output-fbx /path/to/action.fbx
```

主なOption：

- `--cascadeur FILE`: Cascadeur実行ファイルを明示する
- `--timeout SECONDS`: Scene loadとExportの上限時間。既定値は`180`
- `--overwrite`: 既存FBXを置き換える

Export前後で入力`.casc`のfile identityとAnimation sizeを検証します。タイムアウト時は
Cascadeur側で処理が続いている可能性があるため、自動再試行しません。成功時に永続化する
のは指定したFBXだけです。
