# Synty Polygon Skeleton Profile

Synty Polygon 52-bone SkeletonをGodot HumanoidへRetargetするためのCanonical Resourceです。

## Resources

- [`bone_map.tres`](bone_map.tres): `SkeletonProfileHumanoid`用BoneMap
- `rest_pose.tres`: `RESET`を内包する自己完結AnimationLibrary

`bone_map.tres`は再配布可能な設定としてGit管理します。

`rest_pose.tres`はSynty SkeletonのTransform Dataを含むためGit管理しません。ライセンスされた
Godot Project内のResourceから、
[`create_synty_rest_pose_reference.py`](../../../../workflows/synty-animation-to-godot/scripts/create_synty_rest_pose_reference.py)
を使って各利用者が生成します。

このProfileを利用する具体的な生成、配置、Import、検証手順は、
[`Synty Animation to Godot`](../../../../workflows/synty-animation-to-godot/README.md)で管理します。
