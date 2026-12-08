import os, sys
import re
import argparse
import time

### INITIALIZATION ###

def print_to_pipe(text):
	print(text, end='')
	print(text, file=sys.stderr) # For debugging

SPLIT_CHARS = "".join([".", "!", "\\?"])
SPLIT_REGEX = "[" + SPLIT_CHARS + r"]+\S*\s+"

### ARGPARSE ###

parser = argparse.ArgumentParser()
parser.add_argument("input_comment_folder")
parser.add_argument("input_comment_filename")
parser.add_argument("output_comment_folder")
parser.add_argument("output_comment_filename")

args = parser.parse_args()

if (len(args.input_comment_folder) > 0) and ((args.input_comment_folder[-1] != '/') or not os.path.isdir(args.input_comment_folder)):
	print_to_pipe("Bad input_comment_folder")
	sys.exit(1)
if (len(args.output_comment_folder) > 0) and ((args.output_comment_folder[-1] != '/') or not os.path.isdir(args.output_comment_folder)):
	print_to_pipe("Bad output_comment_folder")
	sys.exit(1)

input_file_path = args.input_comment_folder + args.input_comment_filename
output_file_path = args.output_comment_folder + args.output_comment_filename

### START SCRIPT ###

start_time = time.time()

try:
	input_file = open(input_file_path, "r", encoding="utf-8")
except FileNotFoundError:
	print_to_pipe("File \"" + input_file_path + "\" not found!")
	sys.exit(1)
except IsADirectoryError:
	print_to_pipe("\"" + input_file_path + "\" is a directory; could not read")
	sys.exit(1)
except PermissionError:
	print_to_pipe("Could not read \"" + input_file_path + "\" due to permissions granted!")
	sys.exit(1)
except Exception as e:
	print_to_pipe("Other error while reading file \"" + input_file_path + "\": " + str(e))
	sys.exit(1)

file_text = input_file.read().rstrip()
input_file.close()

# Split file text on newline:

file_lines = []

while len(file_text) > 0:
	re_match = re.search("[\n]+", file_text) # files are read in "universal newline" mode, so only check \n
	if re_match is None:
		# not found, rest of the text gets appended
		file_lines.append(file_text)
		break
	else:
		start = re_match.span()[0]
		end = re_match.span()[1]
		#print(file_text[0:end])
		file_lines.append(file_text[0:start+1])
		file_text = file_text[end:]

# Split each line on a period or whatever:

file_sentences = []

for line in file_lines:
	file_sentences.append([])
	while len(line) > 0:
		re_match = re.search(SPLIT_REGEX, line)
		if re_match is None:
			# not found, rest of the text gets appended
			file_sentences[-1].append(line)
			break
		else:
			start = re_match.span()[0]
			end = re_match.span()[1]
			#print(line[0:end])
			file_sentences[-1].append(line[0:end])
			line = line[end:]

# Write each line to the output file:

output_file = open(output_file_path, "w", encoding="utf-8")
for line in file_sentences:
	for sentence in line:
		output_file.write(sentence + "\n")
output_file.close()

### FINISH ###

end_time = time.time()
print_to_pipe(f"Split text in {(end_time - start_time):.3f}s")
