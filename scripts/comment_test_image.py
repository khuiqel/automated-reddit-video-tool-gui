import os, sys
import subprocess
import argparse
import time
import platform

### INITIALIZATION ###

def print_to_pipe(text):
	print(text, end='')
	print(text, file=sys.stderr) # For debugging

MAGICK_CMD = None
if platform.system() == "Windows":
	MAGICK_CMD = "magick"
elif platform.system() == "Darwin":
	print_to_pipe("Mac OS not supported")
	sys.exit(1)
elif platform.system() in ["Linux", "FreeBSD", "OpenBSD", "NetBSD", "DragonFly", "Haiku"]:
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
	"justify":   ["-define", "pango:justify=true"], # possible to align and justify
	# pango options: https://imagemagick.org/script/formats.php
}

### ARGPARSE ###

parser = argparse.ArgumentParser()
parser.add_argument("input_split_comment_folder")
parser.add_argument("input_split_comment_filename")
parser.add_argument("output_image_folder")
parser.add_argument("output_image_filename")
parser.add_argument("-temp", "--temp_folder", required=False)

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

args = parser.parse_args()

if (len(args.input_split_comment_folder) > 0) and ((args.input_split_comment_folder[-1] != '/') or not os.path.isdir(args.input_split_comment_folder)):
	print_to_pipe("Bad input_split_comment_folder")
	sys.exit(1)
if (len(args.output_image_folder) > 0) and ((args.output_image_folder[-1] != '/') or not os.path.isdir(args.output_image_folder)):
	print_to_pipe("Bad output_image_folder")
	sys.exit(1)
if (args.temp_folder is not None) and (len(args.temp_folder) > 0) and ((args.temp_folder[-1] != '/') or not os.path.isdir(args.temp_folder)):
	print_to_pipe("Bad temp_folder")
	sys.exit(1)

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
# Evaluated image parameters:
IMAGE_SIZE = str(IMAGE_WIDTH) + "x" + str(IMAGE_HEIGHT)
IMAGE_SIZE_EXTENDED = str(IMAGE_WIDTH + 2*IMAGE_W_BORDER) + "x" + str(IMAGE_HEIGHT + 2*IMAGE_H_BORDER)

# File paths:
input_image_text_file_path = args.input_split_comment_folder + args.input_split_comment_filename
output_img_temp_file_path = (args.output_image_folder if (args.temp_folder is None) else args.temp_folder) + args.output_image_filename
output_img_file_path = args.output_image_folder + args.output_image_filename

# ImageMagick command arguments:
text_to_image_command_args = [MAGICK_CMD, "-size", IMAGE_SIZE, "-background", IMAGE_BACKGROUND_COLOR, "-fill", IMAGE_FONT_COLOR, "-pointsize", IMAGE_FONT_SIZE]
if IMAGE_FONT_IS_FAMILY:
	text_to_image_command_args.extend(["-family", IMAGE_FONT_NAME])
else:
	text_to_image_command_args.extend(["-font", IMAGE_FONT_NAME])
text_to_image_command_args.extend(IMAGE_TEXT_ALIGN_ARGS)

def text_to_image_func(img_file_name, text_file_name):
	command_args = []
	command_args.extend(text_to_image_command_args)
	command_args.extend(["pango:@" + text_file_name, "-gravity", "center", "-extent", IMAGE_SIZE_EXTENDED, img_file_name])
	return subprocess.run(command_args)
	# https://imagemagick.org/Usage/text/#caption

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

# Split the sentences into their own files, append them, then convert it to an image:

curr_file_read = IMAGE_PARAGRAPH_START

for line in image_text_file_lines:
	line = line[0:-1] # every line should end in a \n
	if IMAGE_SKIP_LF_LINE and line == "\\n":
		continue
	if len(line) == 0:
		curr_file_read += IMAGE_PARAGRAPH_SEP + IMAGE_PARAGRAPH_START
		continue
	if IMAGE_REPLACE_ESCAPE_SEQUENCES:
		line = line.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
	curr_file_read += line

output_file = open(output_img_temp_file_path+".txt", "w", encoding="utf-8")
output_file.write(curr_file_read)
output_file.close()

result = text_to_image_func(output_img_file_path, output_img_temp_file_path+".txt")
os.remove(output_img_temp_file_path+".txt")

if result.returncode:
	print_to_pipe("ERROR: Could not generate the test image " + output_img_file_path)
	sys.exit(1)

### FINISH ###

end_time = time.time()
print_to_pipe(f"Made test image in {(end_time - start_time):.3f}s")
