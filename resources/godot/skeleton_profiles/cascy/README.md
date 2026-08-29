# Cascy Skeleton Profile

CascadeurのCascy SkeletonをGodot HumanoidへRetargetするためのCanonical Resourceです。

- `bone_map.tres`: Cascy 70-bone Skeletonから`SkeletonProfileHumanoid`への対応
- `rest_pose.tres`: Cascy固有のBone Rollを維持したTシルエットの`RESET` AnimationLibrary

## Mapping Policy

- CascyのSkeleton Root兼Root Motion carrierである`pelvis`は、Humanoidの必須`Hips`へ割り当てる
- Humanoidの任意`Root`は未割当とし、同じCascy boneを`Root`と`Hips`へ二重割当しない
- `stomach`を`Spine`、`chest`を`Chest`へ割り当て、任意`UpperChest`は未割当とする
- 各指の`f_*1`、`f_*2`、`f_*3`をHumanoidの3節へ割り当て、末端`f_*4`は未割当とする
- `hair`、`arm_twist_*`、武器chainはHumanoid外のboneとして保持する

Cascy標準Skeletonと、手配下に武器chainを追加した派生Skeletonの両方で同じBoneMapを使用できます。

## Rest Pose Policy

CascyのFBX Restは腕が下がったAポーズ系です。BoneMapだけでTポーズのCharacterへAnimationを
共有すると、Aポーズからの回転差だけが適用され、腕が外側へ開きます。

`rest_pose.tres`はGodotのRest FixerでCascyの元の軸とBone Rollを保持したまま、
`SkeletonProfileHumanoid`のTシルエットへ補正した70 bones × Position / Rotation / Scaleを
自己完結した`RESET`として保持します。最終的な軸上書き後のSkeletonから生成すると左右boneの
rollを二重変換するため、参照Poseとして使用しません。

対象Animation FBXのSkeletonへ次を設定します。

```text
retarget/bone_map                     = Cascy BoneMap
rest_pose/external_animation_library = Cascy REST AnimationLibrary
rest_pose/load_pose                  = 2
rest_pose/selected_animation         = RESET
```

参照Pose自体がTシルエット済みなので、通常Import時の`Fix Silhouette`は無効のまま使用します。
Godot既定の`Overwrite Axis`は有効にし、SkeletonProfileの共通軸へ正規化します。
