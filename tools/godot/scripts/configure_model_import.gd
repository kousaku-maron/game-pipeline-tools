extends SceneTree

const MODEL_PATH_ARGUMENT := "--model-path"
const BONE_MAP_PATH_ARGUMENT := "--bone-map-path"
const REST_POSE_LIBRARY_PATH_ARGUMENT := "--rest-pose-library-path"
const REST_POSE_ANIMATION_ARGUMENT := "--rest-pose-animation"
const ANIMATION_TRIMMING_ARGUMENT := "--animation-trimming"
const SUCCESS_MARKER_ENVIRONMENT_VARIABLE := "CONFIGURE_MODEL_IMPORT_SUCCESS_MARKER"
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
			+ "%s res://path/to/model.fbx %s res://path/to/bone_map.tres "
			+ "[%s res://path/to/rest_pose.tres] [%s RESET] [%s false]"
			% [
				MODEL_PATH_ARGUMENT,
				BONE_MAP_PATH_ARGUMENT,
				REST_POSE_LIBRARY_PATH_ARGUMENT,
				REST_POSE_ANIMATION_ARGUMENT,
				ANIMATION_TRIMMING_ARGUMENT,
			]
		)
		_finish_cli(parse_error)
		return

	var model_path: String = arguments["model_path"]
	var bone_map_path: String = arguments["bone_map_path"]
	var rest_pose_library_path: String = arguments["rest_pose_library_path"]
	var rest_pose_animation: StringName = arguments["rest_pose_animation"]
	var animation_trimming: Variant = arguments["animation_trimming"]
	var error := await configure_model_import(
		model_path,
		bone_map_path,
		rest_pose_library_path,
		rest_pose_animation,
		animation_trimming,
	)

	if error != OK:
		push_error("Failed to configure model import: %s" % error_string(error))
		_finish_cli(error)
		return

	print("Configured model import:")
	print("  model             = ", model_path)
	print("  bone_map          = ", bone_map_path)
	if not rest_pose_library_path.is_empty():
		print("  rest_pose_library = ", rest_pose_library_path)
		print("  rest_pose_animation = ", rest_pose_animation)
	if animation_trimming != null:
		print("  animation_trimming = ", animation_trimming)
	_finish_cli(OK)


func configure_model_import(
	model_path: String,
	bone_map_path: String,
	rest_pose_library_path: String = "",
	rest_pose_animation: StringName = &"RESET",
	animation_trimming: Variant = null,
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

	if not rest_pose_library_path.is_empty() and not rest_pose_library_path.begins_with("res://"):
		push_error(
			"Rest pose library path must start with res://: %s"
			% rest_pose_library_path
		)
		return ERR_INVALID_PARAMETER

	if not rest_pose_library_path.is_empty() and rest_pose_animation.is_empty():
		push_error("Rest pose animation name must not be empty.")
		return ERR_INVALID_PARAMETER

	if animation_trimming != null and not (animation_trimming is bool):
		push_error("Animation trimming must be a bool when specified.")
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

	var rest_pose_library: AnimationLibrary = null
	if not rest_pose_library_path.is_empty():
		if not ResourceLoader.exists(rest_pose_library_path):
			push_error("Rest pose AnimationLibrary not found: %s" % rest_pose_library_path)
			return ERR_FILE_NOT_FOUND

		rest_pose_library = load(rest_pose_library_path) as AnimationLibrary
		if rest_pose_library == null:
			push_error(
				"Resource is not an AnimationLibrary: %s" % rest_pose_library_path
			)
			return ERR_INVALID_DATA
		if not rest_pose_library.has_animation(rest_pose_animation):
			push_error(
				"Rest pose AnimationLibrary has no animation %s: %s"
				% [rest_pose_animation, rest_pose_library_path]
			)
			return ERR_DOES_NOT_EXIST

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
	# Apply BoneMap and optional external rest pose to every Skeleton3D
	# ------------------------------------------------------------

	for key in skeleton_keys:
		var node_options: Dictionary = nodes.get(
			key,
			{}
		)

		# Godot Advanced Import Settings:
		# Skeleton3D -> Retarget -> Bone Map
		node_options["retarget/bone_map"] = bone_map

		if rest_pose_library != null:
			# Godot Advanced Import Settings:
			# Skeleton3D -> Rest Fixer -> Load Pose -> External AnimationLibrary.
			node_options["rest_pose/external_animation_library"] = rest_pose_library
			node_options["rest_pose/load_pose"] = 2
			node_options["rest_pose/selected_animation"] = rest_pose_animation
		elif not node_options.has("rest_pose/external_animation_library"):
			# Keep this key because Godot may remove the Skeleton subresource
			# settings during reimport when it is absent.
			node_options["rest_pose/external_animation_library"] = null

		nodes[key] = node_options

		print("BoneMap assigned: ", key)

	subresources["nodes"] = nodes

	config.set_value(
		"params",
		"_subresources",
		subresources
	)
	if animation_trimming != null:
		config.set_value(
			"params",
			"animation/trimming",
			animation_trimming,
		)

	# ------------------------------------------------------------
	# Save
	# ------------------------------------------------------------

	error = config.save(import_path)

	if error != OK:
		push_error("Failed to save: %s" % import_path)
		return error

	error = await _reimport_model_with_retry(model_path)
	if error != OK:
		return error
	return _write_success_marker()


func _write_success_marker() -> Error:
	var marker_path := OS.get_environment(SUCCESS_MARKER_ENVIRONMENT_VARIABLE)
	if marker_path.is_empty():
		return OK
	var marker := FileAccess.open(marker_path, FileAccess.WRITE)
	if marker == null:
		push_error("Could not write configure success marker: %s" % marker_path)
		return FileAccess.get_open_error()
	marker.store_string("ok\n")
	return OK


func _parse_cli_arguments(arguments: PackedStringArray) -> Dictionary:
	var parsed := {
		"error": OK,
		"message": "",
		"model_path": "",
		"bone_map_path": "",
		"rest_pose_library_path": "",
		"rest_pose_animation": &"RESET",
		"animation_trimming": null,
	}
	var seen_options := {}
	var index := 0

	while index < arguments.size():
		var option := arguments[index]

		if option not in [
			MODEL_PATH_ARGUMENT,
			BONE_MAP_PATH_ARGUMENT,
			REST_POSE_LIBRARY_PATH_ARGUMENT,
			REST_POSE_ANIMATION_ARGUMENT,
			ANIMATION_TRIMMING_ARGUMENT,
		]:
			parsed["error"] = ERR_INVALID_PARAMETER
			parsed["message"] = "Unknown argument: %s" % option
			return parsed

		if seen_options.has(option):
			parsed["error"] = ERR_INVALID_PARAMETER
			parsed["message"] = "Duplicate argument: %s" % option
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

		match option:
			MODEL_PATH_ARGUMENT:
				parsed["model_path"] = value
			BONE_MAP_PATH_ARGUMENT:
				parsed["bone_map_path"] = value
			REST_POSE_LIBRARY_PATH_ARGUMENT:
				parsed["rest_pose_library_path"] = value
			REST_POSE_ANIMATION_ARGUMENT:
				parsed["rest_pose_animation"] = StringName(value)
			ANIMATION_TRIMMING_ARGUMENT:
				if value != "true" and value != "false":
					parsed["error"] = ERR_INVALID_PARAMETER
					parsed["message"] = (
						"%s must be true or false: %s"
						% [ANIMATION_TRIMMING_ARGUMENT, value]
					)
					return parsed
				parsed["animation_trimming"] = value == "true"

		seen_options[option] = true
		index += 2

	if String(parsed["model_path"]).is_empty():
		parsed["error"] = ERR_INVALID_PARAMETER
		parsed["message"] = "Missing required argument: %s" % MODEL_PATH_ARGUMENT
		return parsed

	if String(parsed["bone_map_path"]).is_empty():
		parsed["error"] = ERR_INVALID_PARAMETER
		parsed["message"] = "Missing required argument: %s" % BONE_MAP_PATH_ARGUMENT
		return parsed

	if (
		seen_options.has(REST_POSE_ANIMATION_ARGUMENT)
		and String(parsed["rest_pose_library_path"]).is_empty()
	):
		parsed["error"] = ERR_INVALID_PARAMETER
		parsed["message"] = (
			"%s requires %s"
			% [REST_POSE_ANIMATION_ARGUMENT, REST_POSE_LIBRARY_PATH_ARGUMENT]
		)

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
