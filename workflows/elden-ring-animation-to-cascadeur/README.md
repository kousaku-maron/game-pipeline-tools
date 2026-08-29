# Elden Ring Animation to Cascadeur

Blubber515氏のElden Ring用HKXアニメーションをBlenderへ取り込み、Cascy Skeletonへ
RetargetしてCascadeur向けMulti-Take FBXを生成するWorkflowです。

## Animation Repository

HKXファイルは、以下から別途ダウンロードしてください。

- [Player Animation Repositories Collection](https://www.nexusmods.com/eldenring/mods/3027)

このスクリプトには、Nexus Modsからファイルをダウンロードする機能はありません。

## Intended Use

Elden Ring Animationは、アニメーション制作やゲーム開発を検討する際の参考として利用して
ください。リリースするゲームへのAnimation注入、再パック、または第三者データの再配布を
目的とした利用はやめてください。

## Requirements

- Soulstructを利用できるBlender
- 対象Armatureを含むベースBlendファイル
- HKXと互換性のあるSkeleton ANIBND
  - プレイヤーアニメーションの場合は通常`c0000.anibnd.dcx`
- 取り込み対象のloose HKXファイル
- Cascy参照FBX（利用者が`resources/cascadeur/fbx/cascy.fbx`として配置）

## Cascy Reference Setup

Cascy参照FBXはリポジトリに含まれません。以下のパスへ配置してください。

```text
resources/cascadeur/fbx/cascy.fbx
```

`cascy.fbx`には、`pelvis`をRootとする66 JointのCascy Skeletonと、1つのプロトタイプ
Animation graphが必要です。通常のモデルFBXではなく、Cascadeur互換のAnimation Template
FBXを使用してください。

この参照FBXは、Cascy Action Blendの作成とMulti-Take FBXの生成で共通して使用します。

## Create HKX Action Blend

リポジトリルートから実行します。

```bash
workflows/elden-ring-animation-to-cascadeur/scripts/create_hkx_action_blend.sh \
  --hkx-dir /path/to/hkx-directory \
  --base-blend /path/to/base.blend \
  --skeleton-anibnd /path/to/c0000.anibnd.dcx \
  --output-blend /path/to/output/character.blend \
  --blender /Applications/Blender.app/Contents/MacOS/Blender
```

`--hkx-dir`以下にあるすべての`*.hkx`を再帰的に検索し、個別のActionとして
`--output-blend`で指定した新しいBlendファイルへ格納します。

ベースBlendは変更されません。既存の出力ファイルを置き換える場合は、
`--overwrite`を指定してください。

## Options

- `--name NAME`: Action PrefixとModel Name。省略時は出力Blendのファイル名
- `--armature-name NAME`: 取り込み先Armatureを明示指定
- `--overwrite`: 既存の出力Blendを置き換える
- `--blender FILE`: 使用するBlender実行ファイル

## Create Cascy Action Blend

HKX Action Blendに含まれる全ActionをCascy SkeletonへRetargetします。

```bash
workflows/elden-ring-animation-to-cascadeur/scripts/create_cascy_action_blend.sh \
  --source-blend /path/to/character.blend \
  --output-blend /path/to/output/character_cascy.blend \
  --blender /Applications/Blender.app/Contents/MacOS/Blender
```

Source ArmatureのObject Motionを含むWorld Poseをフレームごとに評価し、
移動成分を直接Cascyの`pelvis`へBakeします。中間のRoot-Motion Blendは作成しません。

Retarget先のSkeletonは、固定参照`resources/cascadeur/fbx/cascy.fbx`から読み込みます。

出力BlendにはCascyのArmatureとRetarget済みの全Actionが含まれます。
元のHKX Action Blendは変更されません。

## Export Cascy Multi-Take FBX

Cascy Action Blendの全Actionを、1 Actionにつき1 TakeとしてFBXへ書き出します。
通常のBlender FBX Exportは使用せず、`resources/cascadeur/fbx/cascy.fbx`のJoint ID、階層、
PreRotation、座標系を維持したままAnimation graphだけを生成します。

```bash
workflows/elden-ring-animation-to-cascadeur/scripts/export_cascy_multitake_fbx.sh \
  --source-blend /path/to/character_cascy.blend \
  --output-fbx /path/to/output/character_cascy.fbx \
  --blender /Applications/Blender.app/Contents/MacOS/Blender
```

この処理はFBX Exportだけを行います。Retarget、Root Motion Bake、再Import、
Take数やBone構造の検証は行いません。

## Directory Boundary

スクリプトはHKXの所属キャラクターを自動判定しません。
`--hkx-dir`で指定したディレクトリが、1つのBlendへ束ねる単位になります。

同じディレクトリには、同一キャラクターかつ同一Skeletonと互換性のあるHKXだけを
配置してください。
