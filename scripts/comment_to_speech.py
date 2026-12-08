import os, sys
import subprocess
import argparse
import time
import platform

### INITIALIZATION ###

def print_to_pipe(text):
	print(text, end='')
	print(text, file=sys.stderr) # For debugging

audioProgramLookup = None
MAGICK_CMD = None
if platform.system() == "Windows":
	audioProgramLookup = {
		"Balabolka": "balcon",
		"eSpeak":    "espeak",
		"eSpeak NG": "espeak-ng",
		"wsay":      "wsay",
	}
	MAGICK_CMD = "magick"
elif platform.system() == "Darwin":
	print_to_pipe("Mac OS not supported")
	sys.exit(1)
elif platform.system() in ["Linux", "FreeBSD", "OpenBSD", "NetBSD", "DragonFly", "Haiku"]:
	audioProgramLookup = {
		"eSpeak":    "espeak",
		"eSpeak NG": "espeak-ng",
	}
	MAGICK_CMD = "magick"
else:
	# Jython and mobile devices
	print_to_pipe("Unknown/unsupported platform")
	sys.exit(1)
# checking the OS can also be done with os.uname().sysname

textAlignmentArgsLookup = {
	"default":   [],
	"left":      ["-define", "pango:align=left"],
	"center":    ["-define", "pango:align=center"],
	"right":     ["-define", "pango:align=right"],
	"justify":   ["-define", "pango:justify=true"], # possible to combine align and justify
	# pango options: https://imagemagick.org/script/formats.php
}

audioCodecLookup = {
	"copy":     "copy",
	"AAC":      "aac",
	"Opus":     "libopus",
	"FLAC":     "flac",
	"Vorbis":   "libvorbis",
	"MP3":      "libmp3lame",
	"ALAC":     "alac",

	"AC-3":     "ac3",
	"E-AC-3":   "eac3",
	"Speex":    "libspeex",
	"TTA":      "tta",
	"WMA2":     "wmav2",
	"MP2":      "libtwolame", # mp2 also exists, though it only does 160k bitrate; ffprobe reports this as mp3 either way
}
audioCodecIsLosslessList = ["copy", "FLAC", "ALAC", "TTA"]

audioPresetKeywordLookup = {
	"copy":     [],
	"AAC":      ["-aac_coder"], # enabling anmr requires -strict experimental
	"Opus":     ["-compression_level"],
	"FLAC":     ["-compression_level"],
	"Vorbis":   [],
	"MP3":      ["-compression_level"],
	"ALAC":     [],

	"AC-3":     [],
	"E-AC-3":   [],
	"Speex":    [],
	"TTA":      [],
	"WMA2":     [],
	"MP2":      [],
}

videoCodecLookup = {
	"H.264":      "libx264",
	"H.265":      "libx265",
	"VP8":        "libvpx",
	"VP9":        "libvpx-vp9",
	"AV1":        "libaom-av1",
	"FFV1":       "ffv1",
	"Ut_Video":   "utvideo",

	"ProRes":           "prores",
	"QuickTime":        "qtrle",
	"CineForm":         "cfhd",
	"H.264_Lossless":   "libx264", #TODO: libx264rgb?
	"VVC":              "libvvenc",
	"EVC":              "libxeve",
}
videoCodecIsLosslessList = ["FFV1", "Ut_Video", "QuickTime", "H.264_Lossless"] + ["ProRes", "CineForm", "VVC"] # The second list isn't lossless, but they don't support CRF mode

videoPresetKeywordLookup = {
	"H.264":      ["-preset"],
	"H.265":      ["-preset"],
	"VP8":        ["-deadline", "-cpu-used"],
	"VP9":        ["-deadline", "-cpu-used"],
	"AV1":        ["-usage",    "-cpu-used"],
	"FFV1":       [],
	"Ut_Video":   ["-pred"],

	"ProRes":           [],
	"QuickTime":        [],
	"CineForm":         ["-quality"],
	"H.264_Lossless":   ["-preset"],
	"VVC":              ["-preset"],
	"EVC":              ["-preset"],
}

videoExtraArgsLookup = {
	"H.264":      [],
	"H.265":      ["-x265-params", "log-level=error"],    # silence unnecessary output, as FFmpeg does not tell libx265 the log level
	"VP8":        ["-b:v", "1G", "-auto-alt-ref", "0"],   # bitrate flag possibly required: https://goughlui.com/2023/12/27/video-codec-round-up-2023-part-4-libvpx-vp8/
	"VP9":        ["-b:v", "0"],                          # definitely required (for CRF mode)
	"AV1":        [],                                     # requires FFmpeg 4.3+ to not require "-b:v 0", 4.4+ to avoid a lossless bug
	"FFV1":       [],                                     # no need for -level 3 as that's the default (found empirically, required ffprobe -debug 1)
	"Ut_Video":   [],

	"ProRes":           [],
	"QuickTime":        [],
	"CineForm":         [],
	"H.264_Lossless":   ["-crf", "0"], # not needed if the codec is removed from videoCodecIsLosslessList, however ["-qp", "0"] might be preferred
	"VVC":              [],
	"EVC":              [],
}



### ARGPARSE ###

#print(sys.argv[1:]);
parser = argparse.ArgumentParser()
parser.add_argument("input_text_folder")
parser.add_argument("input_text_filename")
parser.add_argument("-s", "--input_speech_filename", metavar="input_speech_filename", required=False) # Same folder as text
parser.add_argument("output_mp4_folder")
parser.add_argument("output_mp4_filenames")
parser.add_argument("-temp", "--temp_folder", required=False)
parser.add_argument("-a", "--audio_only", required=False, action="store_true")

parser.add_argument("image_width_input")
parser.add_argument("image_height_input")
parser.add_argument("image_w_border_input")
parser.add_argument("image_h_border_input")
parser.add_argument("font_size_input")
parser.add_argument("font_color_input")
parser.add_argument("background_color_input")
parser.add_argument("paragraph_newline_count")
parser.add_argument("paragraph_tabbed_start")
parser.add_argument("font_name")
parser.add_argument("font_is_family")
parser.add_argument("text_alignment")
parser.add_argument("skip_lf_line")
parser.add_argument("replace_escape_sequences")
parser.add_argument("imageFormat")

parser.add_argument("-n", "--video_replacement_numbers", metavar="video_replacement_numbers", required=False)
parser.add_argument("speechEngine")
parser.add_argument("voiceName")
parser.add_argument("audioEncoder")
parser.add_argument("audioPreset")
parser.add_argument("audioBitrate")
parser.add_argument("videoEncoder")
parser.add_argument("videoPreset1")
parser.add_argument("videoPreset2")
parser.add_argument("pixel_format")
parser.add_argument("crf")
parser.add_argument("fps")
parser.add_argument("faststart_flag")

args = parser.parse_args()

if (len(args.input_text_folder) > 0) and ((args.input_text_folder[-1] != '/') or not os.path.isdir(args.input_text_folder)):
	print_to_pipe("Bad input_text_folder")
	sys.exit(1)
if (len(args.output_mp4_folder) > 0) and ((args.output_mp4_folder[-1] != '/') or not os.path.isdir(args.output_mp4_folder)):
	print_to_pipe("Bad output_mp4_folder")
	sys.exit(1)
if (args.temp_folder is not None) and (len(args.temp_folder) > 0) and ((args.temp_folder[-1] != '/') or not os.path.isdir(args.temp_folder)):
	print_to_pipe("Bad temp_folder")
	sys.exit(1)
if args.output_mp4_filenames.find('$') == -1:
	print_to_pipe("Bad output vid file names")
	sys.exit(1)



### GLOBAL VARS ###

# Image parameters:
IMAGE_W_BORDER = int(args.image_w_border_input)
IMAGE_H_BORDER = int(args.image_h_border_input)
IMAGE_WIDTH = int(args.image_width_input) - 2*IMAGE_W_BORDER
IMAGE_HEIGHT = int(args.image_height_input) - 2*IMAGE_H_BORDER
IMAGE_FONT_SIZE = args.font_size_input
IMAGE_FONT_COLOR = args.font_color_input
IMAGE_BACKGROUND_COLOR = args.background_color_input
IMAGE_PARAGRAPH_SEP = "\n" * int(args.paragraph_newline_count)
IMAGE_PARAGRAPH_START = "\t" if int(args.paragraph_tabbed_start) else ""
IMAGE_FONT_NAME = args.font_name
IMAGE_FONT_IS_FAMILY = int(args.font_is_family)
IMAGE_TEXT_ALIGN_ARGS = textAlignmentArgsLookup[args.text_alignment]
IMAGE_SKIP_LF_LINE = int(args.skip_lf_line)
IMAGE_REPLACE_ESCAPE_SEQUENCES = int(args.replace_escape_sequences)
IMAGE_FORMAT = args.imageFormat
# Evaluated image parameters:
IMAGE_SIZE = str(IMAGE_WIDTH) + "x" + str(IMAGE_HEIGHT)
IMAGE_SIZE_EXTENDED = str(IMAGE_WIDTH + 2*IMAGE_W_BORDER) + "x" + str(IMAGE_HEIGHT + 2*IMAGE_H_BORDER)

# Video parameters:
VIDEO_AUD_CODEC_name = args.audioEncoder
VIDEO_VID_CODEC_name = args.videoEncoder
AUDIO_PROGRAM_CMD = audioProgramLookup[args.speechEngine]
AUDIO_VOICE = args.voiceName
VIDEO_FPS = args.fps # Fun fact: FFmpeg's default framerate is 25. Only answer I could find for why is PAL compatibility, but I think that's just a coincidence.
VIDEO_VID_CRF = args.crf
VIDEO_AUD_CODEC_lib = audioCodecLookup[VIDEO_AUD_CODEC_name]
VIDEO_AUD_BITRATE = args.audioBitrate
VIDEO_AUD_PRESET = args.audioPreset
VIDEO_VID_CODEC_lib = videoCodecLookup[VIDEO_VID_CODEC_name]
VIDEO_VID_PRESET_1 = args.videoPreset1
VIDEO_VID_PRESET_2 = args.videoPreset2
VIDEO_VID_PIXFMT = args.pixel_format
VIDEO_VID_EXTRA_ARGS = videoExtraArgsLookup[VIDEO_VID_CODEC_name]
VIDEO_VID_FASTSTART = int(args.faststart_flag) # Must be int() because bool("0") is True

# File paths:
input_image_text_file_path = args.input_text_folder + args.input_text_filename
output_vid_temp_file_path = (args.output_mp4_folder if (args.temp_folder is None) else args.temp_folder) + args.output_mp4_filenames
output_vid_file_path = args.output_mp4_folder + args.output_mp4_filenames
input_speech_text_file_path = None if (args.input_speech_filename is None) else (args.input_text_folder + args.input_speech_filename)
AUDIO_ONLY = args.audio_only

# ImageMagick command arguments:
text_to_image_command_args = [MAGICK_CMD, "-size", IMAGE_SIZE, "-background", IMAGE_BACKGROUND_COLOR, "-fill", IMAGE_FONT_COLOR, "-pointsize", IMAGE_FONT_SIZE]
if IMAGE_FONT_IS_FAMILY:
	text_to_image_command_args.extend(["-family", IMAGE_FONT_NAME])
else:
	text_to_image_command_args.extend(["-font", IMAGE_FONT_NAME])
text_to_image_command_args.extend(IMAGE_TEXT_ALIGN_ARGS)

# FFmpeg command arguments:
speech_and_image_to_vid_command_args = []
# Video
speech_and_image_to_vid_command_args.extend(["-c:v", VIDEO_VID_CODEC_lib])
speech_and_image_to_vid_command_args.extend(VIDEO_VID_EXTRA_ARGS)
if VIDEO_VID_PRESET_1 != "default":
	speech_and_image_to_vid_command_args.extend([videoPresetKeywordLookup[VIDEO_VID_CODEC_name][0], VIDEO_VID_PRESET_1])
if VIDEO_VID_PRESET_2 != "default":
	speech_and_image_to_vid_command_args.extend([videoPresetKeywordLookup[VIDEO_VID_CODEC_name][1], VIDEO_VID_PRESET_2])
speech_and_image_to_vid_command_args.extend(["-r", VIDEO_FPS])
if VIDEO_VID_CODEC_name not in videoCodecIsLosslessList:
	# unnecessary check as CRF is ignored for lossless codecs
	speech_and_image_to_vid_command_args.extend(["-crf", VIDEO_VID_CRF])
if not (VIDEO_VID_PIXFMT == "" or VIDEO_VID_PIXFMT == "default"):
	speech_and_image_to_vid_command_args.extend(["-pix_fmt", VIDEO_VID_PIXFMT])
if VIDEO_VID_FASTSTART:
	speech_and_image_to_vid_command_args.extend(["-movflags", "+faststart"])
# Audio
speech_and_image_to_vid_command_args.extend(["-c:a", VIDEO_AUD_CODEC_lib])
if VIDEO_AUD_CODEC_name not in audioCodecIsLosslessList:
	# unnecessary check as bitrate is ignored for lossless codecs
	speech_and_image_to_vid_command_args.extend(["-b:a", VIDEO_AUD_BITRATE])
if VIDEO_AUD_PRESET != "default":
	speech_and_image_to_vid_command_args.extend([audioPresetKeywordLookup[VIDEO_AUD_CODEC_name][0], VIDEO_AUD_PRESET])
# Other
speech_and_image_to_vid_command_args.extend(["-loglevel", "error", "-y"]) # loglevels: quiet, fatal, error, warning; note that libx265 needs this set separately: none, error, warning



### GLOBAL FUNCS ###

def text_to_speech_func_balabolka(wav_file_name, text_file_name):
	# Make sure to do -w arg before the -f arg, because sometimes it just won't write to a wav file otherwise
	return subprocess.run([AUDIO_PROGRAM_CMD, "-n", AUDIO_VOICE, "-enc", "utf8", "-w", wav_file_name, "-f", text_file_name])
def text_to_speech_func_espeak(wav_file_name, text_file_name):
	# Voice names have spaces replaced with underscores when printed to the
	# console, but that's fixed before being sent to this script.
	return subprocess.run([AUDIO_PROGRAM_CMD, "-v", AUDIO_VOICE, "-w", wav_file_name, "-f", text_file_name])
def text_to_speech_func_wsay(wav_file_name, text_file_name):
	# This receives the full voice name but only the number is used
	return subprocess.run([AUDIO_PROGRAM_CMD, "-v", AUDIO_VOICE.split(' ')[0], "-o", wav_file_name, "-i", text_file_name])

ttsFunctionLookup = {
	"Balabolka": text_to_speech_func_balabolka,
	"eSpeak":    text_to_speech_func_espeak,
	"eSpeak NG": text_to_speech_func_espeak,
	"wsay":      text_to_speech_func_wsay,
}

text_to_speech_func = ttsFunctionLookup[args.speechEngine]

def text_to_image_func(img_file_name, text_file_name):
	command_args = []
	command_args.extend(text_to_image_command_args)
	command_args.extend(["pango:@" + text_file_name, "-gravity", "center", "-extent", IMAGE_SIZE_EXTENDED, img_file_name])
	return subprocess.run(command_args)
	# https://imagemagick.org/Usage/text/#caption

def speech_and_image_to_vid_func(vid_file_name, wav_file_name, img_file_name):
	command_args = ["ffmpeg", "-i", wav_file_name, "-i", img_file_name]
	command_args.extend(speech_and_image_to_vid_command_args)
	command_args.append(vid_file_name)
	return subprocess.run(command_args)
	# https://ffmpeg.org/ffmpeg.html#Main-options

def gen_output_vid_file_path(num):
	return output_vid_file_path.replace("$", str(num))

def gen_output_wav_file_path_audio_only(num):
	return output_vid_file_path.replace("$", str(num)) # if it's audio-only, then ".wav" is already in the file path
def gen_output_wav_file_path_regular(num):
	return output_vid_temp_file_path.replace("$", str(num)) + ".wav"

def gen_output_wav_temp_file_path_audio_only(num):
	return output_vid_temp_file_path.replace("$", str(num))
def gen_output_wav_temp_file_path_regular(num):
	return output_vid_temp_file_path.replace("$", str(num)) + ".wav"

gen_output_wav_file_path = gen_output_wav_file_path_audio_only if AUDIO_ONLY else gen_output_wav_file_path_regular
gen_output_wav_temp_file_path = gen_output_wav_temp_file_path_audio_only if AUDIO_ONLY else gen_output_wav_temp_file_path_regular

def gen_output_img_file_path(num):
	return output_vid_temp_file_path.replace("$", str(num)) + IMAGE_FORMAT



### START SCRIPT ###

start_time = time.time()

try:
	input_image_text_file = open(input_image_text_file_path, "r", encoding="utf-8")
except FileNotFoundError:
	print_to_pipe("File \"" + input_image_text_file_path + "\" not found!")
	sys.exit(1)
except IsADirectoryError:
	print_to_pipe("\"" + input_image_text_file_path + "\" is a directory; could not read")
	sys.exit(1)
except PermissionError:
	print_to_pipe("Could not read \"" + input_image_text_file_path + "\" due to permissions granted!")
	sys.exit(1)
except Exception as e:
	print_to_pipe("Other error while reading file \"" + input_image_text_file_path + "\": " + str(e))
	sys.exit(1)

image_text_file_lines = input_image_text_file.readlines()
input_image_text_file.close()

speech_text_file_lines = None
if input_speech_text_file_path is not None:
	try:
		input_speech_text_file = open(input_speech_text_file_path, "r", encoding="utf-8")
	except FileNotFoundError:
		print_to_pipe("File \"" + input_speech_text_file_path + "\" not found!")
		sys.exit(1)
	except IsADirectoryError:
		print_to_pipe("\"" + input_speech_text_file_path + "\" is a directory; could not read")
		sys.exit(1)
	except PermissionError:
		print_to_pipe("Could not read \"" + input_speech_text_file_path + "\" due to permissions granted!")
		sys.exit(1)
	except Exception as e:
		print_to_pipe("Other error while reading file \"" + input_speech_text_file_path + "\": " + str(e))
		sys.exit(1)

	speech_text_file_lines = input_speech_text_file.readlines()
	input_speech_text_file.close()
else:
	speech_text_file_lines = image_text_file_lines

if len(image_text_file_lines) != len(speech_text_file_lines):
	print_to_pipe("Lines in image text file and speech text file don't match")
	sys.exit(1)



video_replacement_set = set() # {} is a dictionary
for nums in args.video_replacement_numbers[1:].split(","): # Prepended with "_" to please argparse
	numRange = nums.split("-")
	if len(numRange) > 2:
		print_to_pipe("Bad video replacement list")
		sys.exit(1)
	if len(numRange) == 1:
		# no hyphen
		try:
			video_replacement_set.add(int(numRange[0]))
		except (TypeError, ValueError):
			pass
	else:
		lowerBound = upperBound = None
		try:
			lowerBound = int(numRange[0])
		except (TypeError, ValueError):
			lowerBound = 1
		try:
			upperBound = int(numRange[1])
		except (TypeError, ValueError):
			upperBound = len(image_text_file_lines) # this can go over the actual number of video files, but it doesn't matter

		for i in range(lowerBound, upperBound+1):
			# not necessary to check for existence in a set before adding to it
			video_replacement_set.add(i)
if len(video_replacement_set) == 0:
	# empty arg, so replace/make every video
	for i in range(1, len(image_text_file_lines)+1):
		video_replacement_set.add(i)



files_count = 0            # For the vid_$.mp4 file, as the file number won't match the line number
replaced_files_count = 0   # Helpful print information
created_files_count = 0    # Helpful print information
curr_text_file_read = IMAGE_PARAGRAPH_START

for i in range(len(image_text_file_lines)):
	speech_line = speech_text_file_lines[i]
	image_line = image_text_file_lines[i]
	speech_line = speech_line[0:-1] # every line should end in a \n
	image_line = image_line[0:-1]
	if IMAGE_SKIP_LF_LINE and image_line == "\\n":
		continue
	if len(speech_line) == 0:
		curr_text_file_read += IMAGE_PARAGRAPH_SEP + IMAGE_PARAGRAPH_START
		continue
	if IMAGE_REPLACE_ESCAPE_SEQUENCES:
		image_line = image_line.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
	curr_text_file_read += image_line

	files_count += 1

	if files_count in video_replacement_set:
		# Speech file:
		output_file = open(gen_output_wav_temp_file_path(files_count)+".txt", "w", encoding="utf-8")
		output_file.write(speech_line)
		output_file.close()

		file_already_exists = os.path.exists(gen_output_wav_file_path(files_count)) if AUDIO_ONLY else None
		result = text_to_speech_func(gen_output_wav_file_path(files_count), gen_output_wav_temp_file_path(files_count)+".txt")
		os.remove(gen_output_wav_temp_file_path(files_count)+".txt")

		if result.returncode:
			print_to_pipe("ERROR: Could not generate the audio file for video " + str(files_count))
			sys.exit(1)

		if AUDIO_ONLY:
			replaced_files_count += file_already_exists
			created_files_count += not file_already_exists
		else:
			# Image file:
			output_file = open(gen_output_img_file_path(files_count)+".txt", "w", encoding="utf-8")
			output_file.write(curr_text_file_read)
			output_file.close()

			result = text_to_image_func(gen_output_img_file_path(files_count), gen_output_img_file_path(files_count)+".txt")
			os.remove(gen_output_img_file_path(files_count)+".txt")

			if result.returncode:
				os.remove(gen_output_wav_file_path(files_count))
				print_to_pipe("ERROR: Could not generate the image file for video " + str(files_count))
				sys.exit(1)

			# Video:
			file_already_exists = os.path.exists(gen_output_vid_file_path(files_count))
			result = speech_and_image_to_vid_func(gen_output_vid_file_path(files_count), gen_output_wav_file_path(files_count), gen_output_img_file_path(files_count))

			# Cleanup:
			os.remove(gen_output_wav_file_path(files_count))
			os.remove(gen_output_img_file_path(files_count))

			if result.returncode:
				# Possible for the video and image (and maybe audio) files to get created on error; not sure if they should be removed
				#if os.path.exists(gen_output_vid_file_path(files_count)):
				#	os.remove(gen_output_vid_file_path(files_count))
				print_to_pipe("ERROR: Could not generate the video file for video " + str(files_count))
				sys.exit(1)

			replaced_files_count += file_already_exists
			created_files_count += not file_already_exists



### FINISH ###

end_time = time.time()
print_to_pipe(f"Created {created_files_count} videos and replaced {replaced_files_count} videos in {(end_time - start_time):.3f}s")
