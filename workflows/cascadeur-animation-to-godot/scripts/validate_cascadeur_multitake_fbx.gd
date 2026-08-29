extends SceneTree

const MODEL_PATH_ARGUMENT := "--model-path"
const ROOT_MOTION_TAKE_ARGUMENT := "--root-motion-take"
const IN_PLACE_TAKE_ARGUMENT := "--in-place-take"
const ROOT_BONE_ARGUMENT := "--root-bone"
const MOTION_BONE_ARGUMENT := "--motion-bone"
const MAX_POSITION_MAGNITUDE_ARGUMENT := "--max-position-magnitude"
const POSITION_EPSILON := 0.002
const TIME_EPSILON := 0.0001


func _init() -> void:
	_run.call_deferred()


func _run() -> void:
	if not Engine.is_editor_hint():
		push_error("This validator must run with --editor.")
		quit(ERR_UNAVAILABLE)
		return

	var arguments := _parse_arguments(OS.get_cmdline_user_args())
	if arguments["error"] != OK:
		push_error(arguments["message"])
		quit(arguments["error"])
		return
	quit(_validate(arguments))


func _validate(arguments: Dictionary) -> Error:
	var model_path: String = arguments["model_path"]
	if not FileAccess.file_exists(model_path):
		push_error("Model was not found: %s" % model_path)
		return ERR_FILE_NOT_FOUND
	var import_path := model_path + ".import"
	if not FileAccess.file_exists(import_path):
		push_error("Godot import config was not generated: %s" % import_path)
		return ERR_FILE_NOT_FOUND

	var import_config := ConfigFile.new()
	var config_error := import_config.load(import_path)
	if config_error != OK:
		push_error("Could not read import config: %s" % import_path)
		return config_error
	var post_import_script := String(import_config.get_value("params", "import_script/path", ""))
	if not post_import_script.is_empty():
		push_error("Isolated validation unexpectedly uses a post-import script: %s" % post_import_script)
		return ERR_INVALID_DATA

	var packed := load(model_path) as PackedScene
	if packed == null:
		push_error("Imported FBX is not a PackedScene: %s" % model_path)
		return ERR_INVALID_DATA
	var instance := packed.instantiate()
	root.add_child(instance)
	var skeletons: Array[Skeleton3D] = []
	var players: Array[AnimationPlayer] = []
	_collect_nodes(instance, skeletons, players)
	if skeletons.size() != 1 or players.size() != 1:
		instance.free()
		push_error(
			"Expected one Skeleton3D and one AnimationPlayer; found %d and %d."
			% [skeletons.size(), players.size()]
		)
		return ERR_INVALID_DATA

	var skeleton := skeletons[0]
	var player := players[0]
	var root_bone: StringName = arguments["root_bone"]
	var motion_bone: StringName = arguments["motion_bone"]
	var root_index := skeleton.find_bone(root_bone)
	var motion_index := skeleton.find_bone(motion_bone)
	if root_index < 0 or motion_index < 0:
		instance.free()
		push_error("Required Root/Motion bones are missing: %s, %s" % [root_bone, motion_bone])
		return ERR_INVALID_DATA
	if skeleton.get_bone_parent(root_index) != -1:
		instance.free()
		push_error("Configured Root is not the skeleton root: %s" % root_bone)
		return ERR_INVALID_DATA
	var combined_root_motion := root_index == motion_index
	if not combined_root_motion and skeleton.get_bone_parent(motion_index) != root_index:
		instance.free()
		push_error("Expected %s -> %s." % [root_bone, motion_bone])
		return ERR_INVALID_DATA
	var auxiliary_root_count := 0
	for bone_index in skeleton.get_bone_count():
		if bone_index != root_index and skeleton.get_bone_parent(bone_index) == -1:
			auxiliary_root_count += 1
	if auxiliary_root_count != 0:
		instance.free()
		push_error("Imported skeleton still has %d auxiliary root chains." % auxiliary_root_count)
		return ERR_INVALID_DATA

	var expected_root_motion: Array[String] = arguments["root_motion_takes"]
	var expected_in_place: Array[String] = arguments["in_place_takes"]
	var expected_names := expected_root_motion.duplicate()
	expected_names.append_array(expected_in_place)
	expected_names.sort()
	var observed_names: Array[String] = []
	var observed_max_position := 0.0
	var observed_max_location := ""
	var object_transform_tracks := 0
	var invalid_bone_tracks := 0
	var timing_errors := 0
	var missing_root_tracks: Array[String] = []
	var root_start_errors: Array[String] = []
	var in_place_root_errors: Array[String] = []

	for library_name in player.get_animation_library_list():
		var library := player.get_animation_library(library_name)
		for imported_name in library.get_animation_list():
			if imported_name == &"RESET":
				continue
			var take_name := _short_name(imported_name)
			if take_name in observed_names:
				instance.free()
				push_error("Duplicate imported Take name: %s" % take_name)
				return ERR_ALREADY_EXISTS
			observed_names.append(take_name)
			var animation := library.get_animation(imported_name)
			var root_track := -1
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
					object_transform_tracks += 1
					continue
				var bone_name := track_path.get_subname(0)
				if skeleton.find_bone(bone_name) < 0:
					invalid_bone_tracks += 1
				if track_type == Animation.TYPE_POSITION_3D:
					if bone_name == root_bone:
						root_track = track_index
					for key_index in animation.track_get_key_count(track_index):
						var position: Vector3 = animation.track_get_key_value(track_index, key_index)
						var magnitude := position.length()
						if not position.is_finite():
							instance.free()
							push_error("Non-finite position in %s track %d key %d." % [take_name, track_index, key_index])
							return ERR_INVALID_DATA
						if magnitude > observed_max_position:
							observed_max_position = magnitude
							observed_max_location = "%s %s key=%d value=%s" % [
								take_name,
								track_path,
								key_index,
								position,
							]
				var key_count := animation.track_get_key_count(track_index)
				if key_count > 0:
					var final_key_time := animation.track_get_key_time(track_index, key_count - 1)
					if final_key_time > animation.length + TIME_EPSILON:
						timing_errors += 1

			if root_track < 0:
				missing_root_tracks.append(take_name)
				continue
			var root_key_count := animation.track_get_key_count(root_track)
			if root_key_count <= 0:
				missing_root_tracks.append(take_name)
				continue
			var first_root: Vector3 = animation.track_get_key_value(root_track, 0)
			var root_start_delta := (
				first_root - skeleton.get_bone_rest(root_index).origin
				if combined_root_motion
				else first_root
			)
			var root_start_distance := (
				Vector2(root_start_delta.x, root_start_delta.z).length()
				if combined_root_motion
				else root_start_delta.length()
			)
			if take_name in expected_root_motion and root_start_distance > POSITION_EPSILON:
				root_start_errors.append("%s=%s" % [take_name, first_root])
			if take_name in expected_in_place and not combined_root_motion:
				var max_delta := 0.0
				for key_index in root_key_count:
					var value: Vector3 = animation.track_get_key_value(root_track, key_index)
					max_delta = maxf(max_delta, (value - first_root).length())
				if max_delta > POSITION_EPSILON:
					in_place_root_errors.append("%s=%f" % [take_name, max_delta])

	observed_names.sort()
	var max_position_magnitude: float = arguments["max_position_magnitude"]
	print("GODOT_MODEL ", model_path)
	print("GODOT_BONES ", skeleton.get_bone_count())
	print("GODOT_TAKES ", observed_names)
	print("GODOT_MAX_POSITION ", observed_max_position)
	print("GODOT_MAX_POSITION_LOCATION ", observed_max_location)
	print("GODOT_OBJECT_TRANSFORM_TRACKS ", object_transform_tracks)
	print("GODOT_INVALID_BONE_TRACKS ", invalid_bone_tracks)
	print("GODOT_TIMING_ERRORS ", timing_errors)
	print("GODOT_MISSING_ROOT_TRACKS ", missing_root_tracks)
	print("GODOT_ROOT_START_ERRORS ", root_start_errors)
	print("GODOT_IN_PLACE_ROOT_ERRORS ", in_place_root_errors)

	var failed := (
		observed_names != expected_names
		or observed_max_position > max_position_magnitude
		or object_transform_tracks != 0
		or invalid_bone_tracks != 0
		or timing_errors != 0
		or not missing_root_tracks.is_empty()
		or not root_start_errors.is_empty()
		or not in_place_root_errors.is_empty()
	)
	var bone_count := skeleton.get_bone_count()
	instance.free()
	if failed:
		push_error("Godot default-import validation failed.")
		return ERR_INVALID_DATA
	print(
		"GODOT_VALIDATION_SUCCESS takes=%d bones=%d max_position=%.6f"
		% [observed_names.size(), bone_count, observed_max_position]
	)
	return OK


func _collect_nodes(
	node: Node,
	skeletons: Array[Skeleton3D],
	players: Array[AnimationPlayer],
) -> void:
	if node is Skeleton3D:
		skeletons.append(node)
	elif node is AnimationPlayer:
		players.append(node)
	for child in node.get_children():
		_collect_nodes(child, skeletons, players)


func _short_name(imported_name: StringName) -> String:
	var text := String(imported_name)
	return text.get_slice("|", text.get_slice_count("|") - 1)


func _parse_arguments(arguments: PackedStringArray) -> Dictionary:
	var parsed := {
		"error": OK,
		"message": "",
		"model_path": "",
		"root_motion_takes": [] as Array[String],
		"in_place_takes": [] as Array[String],
		"root_bone": StringName("Root"),
		"motion_bone": StringName("Hips"),
		"max_position_magnitude": 10.0,
	}
	var singleton_options := {}
	var take_names := {}
	var index := 0
	while index < arguments.size():
		var option := arguments[index]
		if option not in [
			MODEL_PATH_ARGUMENT,
			ROOT_MOTION_TAKE_ARGUMENT,
			IN_PLACE_TAKE_ARGUMENT,
			ROOT_BONE_ARGUMENT,
			MOTION_BONE_ARGUMENT,
			MAX_POSITION_MAGNITUDE_ARGUMENT,
		]:
			parsed["error"] = ERR_INVALID_PARAMETER
			parsed["message"] = "Unknown argument: %s" % option
			return parsed
		if index + 1 >= arguments.size():
			parsed["error"] = ERR_INVALID_PARAMETER
			parsed["message"] = "Missing value for %s" % option
			return parsed
		var value := arguments[index + 1].strip_edges()
		if value.is_empty() or value.begins_with("--"):
			parsed["error"] = ERR_INVALID_PARAMETER
			parsed["message"] = "Missing value for %s" % option
			return parsed
		if option in [ROOT_MOTION_TAKE_ARGUMENT, IN_PLACE_TAKE_ARGUMENT]:
			if take_names.has(value):
				parsed["error"] = ERR_INVALID_PARAMETER
				parsed["message"] = "Take is classified more than once: %s" % value
				return parsed
			take_names[value] = true
			if option == ROOT_MOTION_TAKE_ARGUMENT:
				(parsed["root_motion_takes"] as Array[String]).append(value)
			else:
				(parsed["in_place_takes"] as Array[String]).append(value)
		else:
			if singleton_options.has(option):
				parsed["error"] = ERR_INVALID_PARAMETER
				parsed["message"] = "Duplicate argument: %s" % option
				return parsed
			singleton_options[option] = true
			match option:
				MODEL_PATH_ARGUMENT:
					parsed["model_path"] = value
				ROOT_BONE_ARGUMENT:
					parsed["root_bone"] = StringName(value)
				MOTION_BONE_ARGUMENT:
					parsed["motion_bone"] = StringName(value)
				MAX_POSITION_MAGNITUDE_ARGUMENT:
					if not value.is_valid_float() or float(value) <= 0.0:
						parsed["error"] = ERR_INVALID_PARAMETER
						parsed["message"] = "%s must be positive." % option
						return parsed
					parsed["max_position_magnitude"] = float(value)
		index += 2

	if String(parsed["model_path"]).is_empty():
		parsed["error"] = ERR_INVALID_PARAMETER
		parsed["message"] = "Missing required argument: %s" % MODEL_PATH_ARGUMENT
	elif take_names.is_empty():
		parsed["error"] = ERR_INVALID_PARAMETER
		parsed["message"] = "Classify at least one Take."
	return parsed
