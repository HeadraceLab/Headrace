package catalog

import "example.com/bookshelf/cmd/bookshelf"

// Export names the command that prints the catalog.
func Export() string {
	return bookshelf.Name
}
