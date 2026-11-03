# D150 versioned D091 observer for D149/D145

Isolated integration candidate, NOT installed or activated. Existing D147 and legacy D148 remain immutable.
The source is the locally corrected D091 snapshot with LF bytes; SHA-256: d9d4190c61eda4ecf690d150572be8847b4cfb60860c901d4acfaf517845bdef
D149 selects this version for STOPPED, POST_START and RECOVERY. PRE_STOP retains D147.
The D145 pre-execute pin follows the new versioned filename.
This source-only change is NOT a valid D145 profile for production until the exact preimage/source/candidate identity is rebound and retested on node104.
