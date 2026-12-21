// Export occupied leaves from an OctoMap binary map for offline comparison.
#include <octomap/OcTree.h>

#include <iostream>

int main(int argc, char** argv) {
    if (argc != 2) {
        std::cerr << "Usage: export_octomap_voxels MAP.bt\n";
        return 2;
    }
    octomap::OcTree tree(0.05);
    if (!tree.readBinary(argv[1])) {
        return 1;
    }
    std::cout << "x,y,z,size\n";
    for (auto it = tree.begin_leafs(); it != tree.end_leafs(); ++it) {
        if (tree.isNodeOccupied(*it)) {
            std::cout << it.getX() << ',' << it.getY() << ',' << it.getZ()
                      << ',' << it.getSize() << '\n';
        }
    }
    return 0;
}
