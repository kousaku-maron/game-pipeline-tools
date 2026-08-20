extends SceneTree

const MODEL_PATH_ARGUMENT := "--model-path"
const BONE_MAP_PATH_ARGUMENT := "--bone-map-path"
const FS_WAIT_TIMEOUT_SEC := 20.0
const REIMPORT_RETRY_COUNT := 3


func _init() -> void:
	_run.call_deferred()


func _run() -> void:
	if not Engine.is_editor_hint():
		push_error("This script must be run with --editor.")
		_finish_cli(ERR_UNAVAILABLE)
		return

	var arguments := _parse_cli_arguments(OS.get_cmdline_user_args())
	var parse_error: int = arguments["error"]

	if parse_error != OK:
		push_error(arguments["message"])
		push_error(
			"Usage: godot --headless --editor --path <project> --script <script> -- "
			+ "%s res://path/to/model.glb %s res://path/to/bone_map.tres"
			% [MODEL_PATH_ARGUMENT, BONE_MAP_PATH_ARGUMENT]
		)
		_finish_cli(parse_error)
		return

	var model_path: String = arguments["model_path"]
	var bone_map_path: String = arguments["bone_map_path"]
	var error := await configure_model_import(
		model_path,
		bone_map_path,
	)

	if error != OK:
		push_error("Failed to configure model import: %s" % error_string(error))
		_finish_cli(error)
		return

	print("Configured model import:")
	print("  model    = ", model_path)
	print("  bone_map = ", bone_map_path)
	_finish_cli(OK)


func configure_model_import(
	model_path: String,
	bone_map_path: String,
) -> Error:
	# ------------------------------------------------------------
	# Validate
	# ------------------------------------------------------------
	if not model_path.begins_with("res://"):
		push_error("Model path must start with res://: %s" % model_path)
		return ERR_INVALID_PARAMETER

	if not bone_map_path.begins_with("res://"):
		push_error("BoneMap path must start with res://: %s" % bone_map_path)
		return ERR_INVALID_PARAMETER

	if not FileAccess.file_exists(model_path):
		push_error("Model not found: %s" % model_path)
		return ERR_FILE_NOT_FOUND

	if not ResourceLoader.exists(bone_map_path):
		push_error("BoneMap not found: %s" % bone_map_path)
		return ERR_FILE_NOT_FOUND

	var bone_map := load(bone_map_path) as BoneMap

	if bone_map == null:
		push_error("Resource is not a BoneMap: %s" % bone_map_path)
		return ERR_INVALID_DATA

	if bone_map.profile == null:
		push_error("BoneMap has no SkeletonProfile: %s" % bone_map_path)
		return ERR_INVALID_DATA

	if not bone_map.profile is SkeletonProfileHumanoid:
		push_error("BoneMap profile is not SkeletonProfileHumanoid: %s" % bone_map_path)
		return ERR_INVALID_DATA

	# ------------------------------------------------------------
	# Ensure initial import exists
	# ------------------------------------------------------------

	var import_path := model_path + ".import"
	var file_system := EditorInterface.get_resource_filesystem()

	if not FileAccess.file_exists(import_path):
		file_system.update_file(model_path)
		if not await _wait_for_file_type(file_system, model_path, FS_WAIT_TIMEOUT_SEC):
			push_error("Model file was not indexed: %s" % model_path)
			return ERR_FILE_NOT_FOUND

		file_system.reimport_files(
			PackedStringArray([model_path])
		)

	if not await _wait_for_file_type(file_system, model_path, FS_WAIT_TIMEOUT_SEC):
		push_error("Import file was not generated: %s" % import_path)
		return ERR_CANT_CREATE

	# ------------------------------------------------------------
	# Read .import
	# ------------------------------------------------------------

	var config := ConfigFile.new()
	var error := config.load(import_path)

	if error != OK:
		push_error("Failed to load: %s" % import_path)
		return error

	var subresources: Dictionary = config.get_value(
		"params",
		"_subresources",
		{}
	)

	var nodes: Dictionary = subresources.get(
		"nodes",
		{}
	)
	var skeleton_keys: Array[String] = []

	# Reuse the original import keys after the first configuration. The imported
	# Skeleton3D may have a different name after retargeting.
	for node_key in nodes:
		var existing_options: Dictionary = nodes[node_key]

		if str(node_key).begins_with("PATH:") and existing_options.has("retarget/bone_map"):
			skeleton_keys.append(node_key)

	# On the first run only, discover Skeleton3D paths from the imported scene.
	if skeleton_keys.is_empty():
		var packed_scene := load(model_path) as PackedScene

		if packed_scene == null:
			push_error("Model could not be loaded as PackedScene: %s" % model_path)
			return ERR_INVALID_DATA

		var root := packed_scene.instantiate()
		var skeleton_paths: Array[String] = []

		_collect_skeleton_paths(
			root,
			root,
			skeleton_paths,
		)

		root.free()

		for skeleton_path in skeleton_paths:
			skeleton_keys.append("PATH:" + skeleton_path)

	if skeleton_keys.is_empty():
		push_error("No Skeleton3D found in: %s" % model_path)
		return ERR_DOES_NOT_EXIST

	# ------------------------------------------------------------
	# Apply BoneMap to every Skeleton3D
	# ------------------------------------------------------------

	for key in skeleton_keys:
		var node_options: Dictionary = nodes.get(
			key,
			{}
		)

		# Godot Advanced Import Settings:
		# Skeleton3D -> Retarget -> Bone Map
		node_options["retarget/bone_map"] = bone_map

		# Keep this key because Godot may remove the Skeleton subresource
		# settings during reimport when it is absent.
		if not node_options.has("rest_pose/external_animation_library"):
			node_options["rest_pose/external_animation_library"] = null

		nodes[key] = node_options

		print("BoneMap assigned: ", key)

	subresources["nodes"] = nodes

	config.set_value(
		"params",
		"_subresources",
		subresources
	)

	# ------------------------------------------------------------
	# Save
	# ------------------------------------------------------------

	error = config.save(import_path)

	if error != OK:
		push_error("Failed to save: %s" % import_path)
		return error

	return await _reimport_model_with_retry(model_path)


func _parse_cli_arguments(arguments: PackedStringArray) -> Dictionary:
	var parsed := {
		"error": OK,
		"message": "",
		"model_path": "",
		"bone_map_path": "",
	}
	var index := 0

	while index < arguments.size():
		var option := arguments[index]

		if option != MODEL_PATH_ARGUMENT and option != BONE_MAP_PATH_ARGUMENT:
			parsed["error"] = ERR_INVALID_PARAMETER
			parsed["message"] = "Unknown argument: %s" % option
			return parsed

		if index + 1 >= arguments.size():
			parsed["error"] = ERR_INVALID_PARAMETER
			parsed["message"] = "Missing value for argument: %s" % option
			return parsed

		var value := arguments[index + 1].strip_edges()

		if value.is_empty() or value.begins_with("--"):
			parsed["error"] = ERR_INVALID_PARAMETER
			parsed["message"] = "Missing value for argument: %s" % option
			return parsed

		var key := "model_path" if option == MODEL_PATH_ARGUMENT else "bone_map_path"

		if not String(parsed[key]).is_empty():
			parsed["error"] = ERR_INVALID_PARAMETER
			parsed["message"] = "Duplicate argument: %s" % option
			return parsed

		parsed[key] = value
		index += 2

	if String(parsed["model_path"]).is_empty():
		parsed["error"] = ERR_INVALID_PARAMETER
		parsed["message"] = "Missing required argument: %s" % MODEL_PATH_ARGUMENT
		return parsed

	if String(parsed["bone_map_path"]).is_empty():
		parsed["error"] = ERR_INVALID_PARAMETER
		parsed["message"] = "Missing required argument: %s" % BONE_MAP_PATH_ARGUMENT

	return parsed


func _finish_cli(error: int) -> void:
	quit(error)


func _wait_for_scan_idle(
	file_system: EditorFileSystem,
	tree: SceneTree,
	timeout_sec: float,
) -> bool:
	var timeout := Time.get_ticks_msec() + int(timeout_sec * 1000.0)

	while file_system.is_scanning():
		if Time.get_ticks_msec() >= timeout:
			return false
		await tree.process_frame

	return true


func _wait_for_file_type(
	file_system: EditorFileSystem,
	model_path: String,
	timeout_sec: float,
) -> bool:
	var tree := self
	var timeout := Time.get_ticks_msec() + int(timeout_sec * 1000.0)

	while Time.get_ticks_msec() < timeout:
		if not file_system.get_file_type(model_path).is_empty():
			return true

		if not file_system.is_scanning():
			file_system.update_file(model_path)

		await tree.process_frame

	return false


func _reimport_model_with_retry(model_path: String) -> Error:
	var file_system := EditorInterface.get_resource_filesystem()
	var tree := self

	if not await _wait_for_file_type(file_system, model_path, FS_WAIT_TIMEOUT_SEC):
		push_error("Model file not indexed in editor filesystem: %s" % model_path)
		return ERR_FILE_NOT_FOUND

	if not await _wait_for_scan_idle(file_system, tree, FS_WAIT_TIMEOUT_SEC):
		push_error("Timeout while waiting for editor filesystem to become idle.")
		return ERR_BUSY

	for i in range(REIMPORT_RETRY_COUNT):
		# Avoid reimporting again in the same frame and wait for the editor to settle.
		await tree.process_frame

		file_system.reimport_files(PackedStringArray([model_path]))

		# Wait for the reimported state to settle. Retry if it does not.
		if await _wait_for_file_type(file_system, model_path, FS_WAIT_TIMEOUT_SEC) and await _wait_for_scan_idle(file_system, tree, FS_WAIT_TIMEOUT_SEC):
			return OK

		file_system.update_file(model_path)
		if not await _wait_for_file_type(file_system, model_path, FS_WAIT_TIMEOUT_SEC):
			push_error("Reimport retry failed to rediscover file: %s (attempt=%d)" % [model_path, i + 1])
			return ERR_FILE_NOT_FOUND

	# Reaching this point means all reimport attempts failed.
	return ERR_CANT_CREATE


func _collect_skeleton_paths(
	root: Node,
	node: Node,
	result: Array[String],
) -> void:
	if node is Skeleton3D:
		result.append(
			str(root.get_path_to(node))
		)

	for child in node.get_children():
		_collect_skeleton_paths(
			root,
			child,
			result,
		)
