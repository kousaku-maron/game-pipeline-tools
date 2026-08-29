extends SceneTree

const MODEL_PATH_ARGUMENT := "--model-path"
const BONE_MAP_PATH_ARGUMENT := "--bone-map-path"
const REST_POSE_LIBRARY_PATH_ARGUMENT := "--rest-pose-library-path"
const EXPECTED_TAKES_ARGUMENT := "--expected-takes"
const EXPECTED_BONE_COUNT := 52
const REST_POSE_ANIMATION := &"RESET"
const EXTERNAL_REST_POSE_LOAD_MODE := 2
const SUCCESS_MARKER_ENVIRONMENT_VARIABLE := "SYNTY_VALIDATION_SUCCESS_MARKER"


func _init() -> void:
	_run.call_deferred()


func _run() -> void:
	if not Engine.is_editor_hint():
		push_error("This validator must be run with --editor.")
		quit(ERR_UNAVAILABLE)
		return

	var arguments := _parse_cli_arguments(OS.get_cmdline_user_args())
	if arguments["error"] != OK:
		push_error(arguments["message"])
		quit(arguments["error"])
		return

	var error := validate_animation_pack(
		arguments["model_path"],
		arguments["bone_map_path"],
		arguments["rest_pose_library_path"],
		arguments["expected_takes"],
	)
	quit(error)


func validate_animation_pack(
	model_path: String,
	bone_map_path: String,
	rest_pose_library_path: String,
	expected_takes: int,
) -> Error:
	if not FileAccess.file_exists(model_path):
		push_error("Model was not found: %s" % model_path)
		return ERR_FILE_NOT_FOUND
	var import_path := model_path + ".import"
	if not FileAccess.file_exists(import_path):
		push_error("Model import config was not found: %s" % import_path)
		return ERR_FILE_NOT_FOUND

	var config := ConfigFile.new()
	var error := config.load(import_path)
	if error != OK:
		push_error("Failed to load import config: %s" % import_path)
		return error
	if bool(config.get_value("params", "animation/trimming", true)):
		push_error("Synty animation trimming must be false: %s" % import_path)
		return ERR_INVALID_DATA

	var subresources: Dictionary = config.get_value("params", "_subresources", {})
	var nodes: Dictionary = subresources.get("nodes", {})
	var configured_skeletons: Array[Dictionary] = []
	for node_key in nodes:
		var options: Dictionary = nodes[node_key]
		if str(node_key).begins_with("PATH:") and options.has("retarget/bone_map"):
			configured_skeletons.append(options)
	if configured_skeletons.size() != 1:
		push_error(
			"Expected one configured Synty Skeleton3D, found %d."
			% configured_skeletons.size()
		)
		return ERR_INVALID_DATA

	var import_options := configured_skeletons[0]
	var configured_bone_map := import_options.get("retarget/bone_map") as BoneMap
	if configured_bone_map == null:
		push_error("Configured retarget resource is not a BoneMap.")
		return ERR_INVALID_DATA
	if configured_bone_map.resource_path != bone_map_path:
		push_error(
			"Configured BoneMap differs: expected=%s actual=%s"
			% [bone_map_path, configured_bone_map.resource_path]
		)
		return ERR_INVALID_DATA
	if not configured_bone_map.profile is SkeletonProfileHumanoid:
		push_error("Configured BoneMap is not Humanoid: %s" % bone_map_path)
		return ERR_INVALID_DATA

	var configured_rest_library := (
		import_options.get("rest_pose/external_animation_library") as AnimationLibrary
	)
	if configured_rest_library == null:
		push_error("External rest pose AnimationLibrary is not configured.")
		return ERR_INVALID_DATA
	if configured_rest_library.resource_path != rest_pose_library_path:
		push_error(
			"Configured rest pose library differs: expected=%s actual=%s"
			% [rest_pose_library_path, configured_rest_library.resource_path]
		)
		return ERR_INVALID_DATA
	if not configured_rest_library.has_animation(REST_POSE_ANIMATION):
		push_error("Rest pose library has no RESET Animation.")
		return ERR_INVALID_DATA
	if int(import_options.get("rest_pose/load_pose", -1)) != EXTERNAL_REST_POSE_LOAD_MODE:
		push_error("Rest Fixer load_pose must be 2 (external AnimationLibrary).")
		return ERR_INVALID_DATA
	if StringName(import_options.get("rest_pose/selected_animation", &"")) != REST_POSE_ANIMATION:
		push_error("Rest Fixer selected animation must be RESET.")
		return ERR_INVALID_DATA

	var packed_scene := load(model_path) as PackedScene
	if packed_scene == null:
		push_error("Imported model is not a PackedScene: %s" % model_path)
		return ERR_INVALID_DATA
	var root := packed_scene.instantiate()
	var skeletons: Array[Skeleton3D] = []
	var animation_players: Array[AnimationPlayer] = []
	_collect_nodes(root, skeletons, animation_players)
	if skeletons.size() != 1:
		root.free()
		push_error("Expected one imported Skeleton3D, found %d." % skeletons.size())
		return ERR_INVALID_DATA
	if animation_players.is_empty():
		root.free()
		push_error("Imported Synty scene has no AnimationPlayer.")
		return ERR_INVALID_DATA

	var skeleton := skeletons[0]
	if skeleton.get_bone_count() != EXPECTED_BONE_COUNT:
		var actual_bones := skeleton.get_bone_count()
		root.free()
		push_error(
			"Imported Synty Skeleton has %d bones, expected %d."
			% [actual_bones, EXPECTED_BONE_COUNT]
		)
		return ERR_INVALID_DATA
	for prop_and_parents in [
		[&"Prop_L", [&"LeftHand", &"Hand_L"]],
		[&"Prop_R", [&"RightHand", &"Hand_R"]],
	]:
		var prop_name: StringName = prop_and_parents[0]
		var prop_index := skeleton.find_bone(prop_name)
		if prop_index < 0:
			root.free()
			push_error("Imported Synty Skeleton is missing %s." % prop_name)
			return ERR_INVALID_DATA
		var parent_index := skeleton.get_bone_parent(prop_index)
		var parent_name: StringName = (
			skeleton.get_bone_name(parent_index) if parent_index >= 0 else &""
		)
		if parent_name not in prop_and_parents[1]:
			root.free()
			push_error(
				"%s parent is %s, expected a mapped Hand bone."
				% [prop_name, parent_name]
			)
			return ERR_INVALID_DATA

	var animation_names := {}
	var object_tracks := 0
	var invalid_bone_tracks := 0
	var final_key_errors := 0
	for player in animation_players:
		for animation_name in player.get_animation_list():
			if animation_name == REST_POSE_ANIMATION:
				continue
			if animation_names.has(animation_name):
				root.free()
				push_error("Duplicate imported animation name: %s" % animation_name)
				return ERR_ALREADY_EXISTS
			animation_names[animation_name] = true
			var animation := player.get_animation(animation_name)
			for track_index in animation.get_track_count():
				var track_type := animation.track_get_type(track_index)
				if track_type not in [
					Animation.TYPE_POSITION_3D,
					Animation.TYPE_ROTATION_3D,
					Animation.TYPE_SCALE_3D,
				]:
					continue
				var track_path := animation.track_get_path(track_index)
				if track_path.get_subname_count() == 0:
					object_tracks += 1
					continue
				var bone_name := track_path.get_subname(0)
				if skeleton.find_bone(bone_name) < 0:
					invalid_bone_tracks += 1
				var key_count := animation.track_get_key_count(track_index)
				if key_count > 0:
					var final_key_time := animation.track_get_key_time(
						track_index,
						key_count - 1,
					)
					if final_key_time > animation.length + 0.00001:
						final_key_errors += 1

	var take_count := animation_names.size()
	root.free()
	if take_count == 0:
		push_error("Imported Synty scene has no animation Takes.")
		return ERR_INVALID_DATA
	if expected_takes > 0 and take_count != expected_takes:
		push_error(
			"Imported Take count differs: expected=%d actual=%d"
			% [expected_takes, take_count]
		)
		return ERR_INVALID_DATA
	if object_tracks != 0:
		push_error("Imported Synty animations contain %d object transform tracks." % object_tracks)
		return ERR_INVALID_DATA
	if invalid_bone_tracks != 0:
		push_error("Imported Synty animations contain %d invalid bone tracks." % invalid_bone_tracks)
		return ERR_INVALID_DATA
	if final_key_errors != 0:
		push_error("Imported Synty animations have %d keys beyond Animation.length." % final_key_errors)
		return ERR_INVALID_DATA

	var marker_error := _write_success_marker()
	if marker_error != OK:
		return marker_error
	print(
		"SYNTY_VALIDATION_SUCCESS model=%s takes=%d bones=%d object_tracks=0 invalid_bone_tracks=0"
		% [model_path, take_count, EXPECTED_BONE_COUNT]
	)
	return OK


func _write_success_marker() -> Error:
	var marker_path := OS.get_environment(SUCCESS_MARKER_ENVIRONMENT_VARIABLE)
	if marker_path.is_empty():
		return OK
	var marker := FileAccess.open(marker_path, FileAccess.WRITE)
	if marker == null:
		push_error("Could not write validation success marker: %s" % marker_path)
		return FileAccess.get_open_error()
	marker.store_string("ok\n")
	return OK


func _collect_nodes(
	node: Node,
	skeletons: Array[Skeleton3D],
	animation_players: Array[AnimationPlayer],
) -> void:
	if node is Skeleton3D:
		skeletons.append(node)
	elif node is AnimationPlayer:
		animation_players.append(node)
	for child in node.get_children():
		_collect_nodes(child, skeletons, animation_players)


func _parse_cli_arguments(arguments: PackedStringArray) -> Dictionary:
	var parsed := {
		"error": OK,
		"message": "",
		"model_path": "",
		"bone_map_path": "",
		"rest_pose_library_path": "",
		"expected_takes": 0,
	}
	var seen := {}
	var index := 0
	while index < arguments.size():
		var option := arguments[index]
		if option not in [
			MODEL_PATH_ARGUMENT,
			BONE_MAP_PATH_ARGUMENT,
			REST_POSE_LIBRARY_PATH_ARGUMENT,
			EXPECTED_TAKES_ARGUMENT,
		]:
			parsed["error"] = ERR_INVALID_PARAMETER
			parsed["message"] = "Unknown argument: %s" % option
			return parsed
		if seen.has(option):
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
			EXPECTED_TAKES_ARGUMENT:
				if not value.is_valid_int() or int(value) <= 0:
					parsed["error"] = ERR_INVALID_PARAMETER
					parsed["message"] = "%s must be a positive integer." % option
					return parsed
				parsed["expected_takes"] = int(value)
		seen[option] = true
		index += 2

	for required_option in [
		[MODEL_PATH_ARGUMENT, "model_path"],
		[BONE_MAP_PATH_ARGUMENT, "bone_map_path"],
		[REST_POSE_LIBRARY_PATH_ARGUMENT, "rest_pose_library_path"],
	]:
		if String(parsed[required_option[1]]).is_empty():
			parsed["error"] = ERR_INVALID_PARAMETER
			parsed["message"] = "Missing required argument: %s" % required_option[0]
			return parsed
	return parsed
