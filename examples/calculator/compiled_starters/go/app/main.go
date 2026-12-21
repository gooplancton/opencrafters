package main

import (
	"bufio"
	"fmt"
	"os"
	"strconv"
	"strings"
)

// Ensures gofmt doesn't remove the "strconv" import in stage 1 (feel free to remove this!)
var _ = strconv.ParseFloat

func main() {
	line, _ := bufio.NewReader(os.Stdin).ReadString('\n')
	line = strings.TrimSpace(line)

	// You can use print statements as follows for debugging, they'll be visible when running tests.
	fmt.Fprintln(os.Stderr, "Logs from your program will appear here!")

	// Uncomment the code below to pass the first stage
	// number, err := strconv.ParseFloat(line, 64)
	// if err != nil {
	// 	os.Exit(1)
	// }
	// fmt.Println(number)
}
