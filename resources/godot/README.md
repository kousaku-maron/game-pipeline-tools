# Godot Resources

複数のWorkflowから再利用するCanonical Godot Resourceを管理します。

ここに置くResourceは、特定Projectへ直接参照させるものではありません。利用するWorkflowが
明示した`res://` Pathへコピーし、[`tools/godot`](../../tools/godot/README.md)のCLIへ渡します。

Project固有の`.import`、`.godot` Cache、生成したModelやAnimationLibraryは管理しません。
再配布できないResourceは正確なPathを`.gitignore`へ登録し、各利用者がローカル生成します。

## Skeleton Profiles

- [Cascy](skeleton_profiles/cascy/README.md)
- [Synty Polygon](skeleton_profiles/synty_polygon/README.md)
- [VRM](skeleton_profiles/vrm/README.md)
