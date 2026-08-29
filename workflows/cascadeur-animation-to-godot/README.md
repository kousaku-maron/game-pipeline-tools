# Cascadeur Animation to Godot

複数のCascadeur `.casc`を、Root Motion付きの1つのMulti-Take FBXへ変換します。入力と
最終FBXだけを永続データとし、manifest、single-Take FBX、Blend、検証用Godot Projectは
すべて1回の実行内で生成・検証・削除します。

## Usage

```bash
/path/to/game-pipeline-tools/workflows/cascadeur-animation-to-godot/scripts/build_cascadeur_multitake_fbx.sh \
  --root-motion-casc /path/to/actions/action_001.casc \
  --root-motion-casc /path/to/actions/action_002.casc \
  --root-motion-casc /path/to/phase_transition/phase_transition_1_to_2.casc \
  --in-place-casc /path/to/idle/idle.casc \
  --output-fbx /path/to/character_animation.fbx \
  --root-bone pelvis \
  --motion-bone pelvis \
  --cascadeur /Applications/Cascadeur.app/Contents/MacOS/cascadeur \
  --blender /Applications/Blender.app/Contents/MacOS/Blender \
  --godot /Applications/Godot.app/Contents/MacOS/Godot
```

Take名は`.casc`のfilename stemです。入力順には依存せず、Take名の昇順で処理します。同名
Takeは大文字・小文字を区別せず拒否します。すべてのTakeを次のどちらかへ明示分類します。

- `--root-motion-casc`: Motion boneの水平移動をRoot Motion化する
- `--in-place-casc`: Root/Motion boneを変更しない

既存出力を置き換える場合だけ`--overwrite`を指定してください。`--dry-run`は入力、分類、
決定した順序、出力先、実行ファイルを検証して表示し、ファイルを作りません。

## Authoring Contract

`Root -> Hips`のようにRootとMotion boneが分かれたSkeletonと、Cascyの`pelvis`のように
1つのboneが両方を兼ねるSkeletonを扱えます。後者は`--root-bone pelvis --motion-bone pelvis`
のように同じ名前を指定します。WorkflowはRoot Motion Takeごとに次を行います。

1. Motion boneの最初の水平位置をclip原点にする
2. 分離型では最初のframeからの水平変位だけをRootへ移す
3. 単一Root型では同じbone上の水平変位を保持したまま開始位置を原点合わせする
4. Rootを最初のframeでRest位置へ合わせ、地面平面上の開始変位をゼロにする
5. 上下移動と回転をauthored animationのboneへ残す
6. Motion boneの回転からRoot yawを推測しない
7. 武器などRootと並列だったtop-level chainをRoot配下へ移し、全frameの姿勢を補償する

分離型で入力Rootが既に動いている場合は、2経路のRoot Motionを暗黙に合成せず失敗します。
必要なRoot Motion policyは`.casc`ごとにCLIで明示するため、移動量による自動判定はありません。

## Pipeline

```text
.casc files
  -> Cascadeur animation-only FBX export (binary, Y-up, baked joints)
  -> Blender Action integration
  -> identity Armature / meter-space rebake
  -> shared Blender Root Motion tool
  -> Cascadeur-native Multi-Take FBX direct encoding
  -> Blender all-frame round-trip validation
  -> isolated Godot default-import validation
  -> final .fbx
```

最終encodeではBlenderの通常のFBX Export operatorを使いません。最初のCascadeur raw FBXを
templateにし、Joint graph、PreRotation、Y-up、`UnitScaleFactor=1.0`（cm）を保持したまま
Animation graphをTakeごとに直接生成します。これにより、過去の`FBX_SCALE_UNITS`経由で
non-Root translationだけが100倍になる経路を除外します。

保存前に次を検証します。

- Root Motion bake後の全Action・全frame・全bone pose
- final FBXをBlenderへ再importした全Action・全frame・全bone pose
- Take名、frame range、入力と同一のbone hierarchy
- Root Motion TakeのRoot開始変位と、分離型におけるin-place TakeのRoot静止
- post-import scriptなしの隔離Godot default import
- Godot上の最大positionが既定10m以下（100倍unit regressionの検出）

Godot Project側のBoneMap、Rest Pose、AnimationLibrary抽出、rigへの登録は、このWorkflowの
出力FBXを配置した後のproject固有設定です。このWorkflowはそれらを推測・変更しません。

## Persistent Data

成功時に残る生成物は`--output-fbx`だけです。実行中のFBX、Blend、検証Project、reportは
一時directoryから削除します。Cascadeur timeoutだけは実行状態を確定できないため自動再試行
せず、その実行のwork directoryを調査用に保持してpathを表示します。
