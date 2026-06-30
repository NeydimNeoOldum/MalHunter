import os
import random
import time
import argparse
import string

def simulate_file_activity(test_dir, intensity=1, duration=60):
    """
    Safely simulates file activity that might resemble ransomware behavior.
    
    Parameters:
    - test_dir: Directory to use for test files (should be empty)
    - intensity: 1-10 scale of activity intensity (files per second)
    - duration: How long to run the test in seconds
    """
    print(f"Starting harmless file activity simulation in: {test_dir}")
    print("Press Ctrl+C to stop at any time")
    
    # Create test directory if it doesn't exist
    if not os.path.exists(test_dir):
        os.makedirs(test_dir)
    
    # Ensure test directory is empty or warn user
    if os.listdir(test_dir):
        response = input(f"Directory {test_dir} is not empty. Continue anyway? (y/n): ")
        if response.lower() != 'y':
            print("Test aborted.")
            return
    
    # File operations to simulate
    operations = [
        "create",
        "modify",
        "rename",
        "delete"
    ]
    
    # Track created files to operate on them
    created_files = []
    
    try:
        start_time = time.time()
        file_counter = 0
        
        while time.time() - start_time < duration:
            # Scale operations per second based on intensity
            ops_per_second = intensity * 3
            
            for _ in range(ops_per_second):
                # Pick a random operation
                operation = random.choice(operations)
                
                if operation == "create" or not created_files:
                    # Create a new file with random content
                    filename = f"test_{file_counter}_{random.randint(1000, 9999)}.txt"
                    file_path = os.path.join(test_dir, filename)
                    
                    with open(file_path, 'w') as f:
                        # Write random content
                        size = random.randint(10, 1000)
                        f.write(''.join(random.choices(string.ascii_letters + string.digits, k=size)))
                    
                    created_files.append(file_path)
                    file_counter += 1
                    print(f"Created: {file_path}")
                    
                elif operation == "modify" and created_files:
                    # Modify an existing file
                    file_path = random.choice(created_files)
                    if os.path.exists(file_path):
                        with open(file_path, 'a') as f:
                            f.write(''.join(random.choices(string.ascii_letters + string.digits, k=10)))
                        print(f"Modified: {file_path}")
                    
                elif operation == "rename" and created_files:
                    # Rename an existing file
                    file_path = random.choice(created_files)
                    if os.path.exists(file_path):
                        new_name = f"renamed_{file_counter}_{random.randint(1000, 9999)}.txt"
                        new_path = os.path.join(test_dir, new_name)
                        
                        os.rename(file_path, new_path)
                        created_files.remove(file_path)
                        created_files.append(new_path)
                        print(f"Renamed: {file_path} -> {new_path}")
                    
                elif operation == "delete" and created_files:
                    # Delete an existing file
                    file_path = random.choice(created_files)
                    if os.path.exists(file_path):
                        os.remove(file_path)
                        created_files.remove(file_path)
                        print(f"Deleted: {file_path}")
            
            # Sleep to control rate of operations
            time.sleep(1)
            
    except KeyboardInterrupt:
        print("\nTest interrupted by user.")
    
    print(f"\nTest complete. {file_counter} files processed.")
    print(f"Files remaining in test directory: {len([f for f in created_files if os.path.exists(f)])}")
    
    # Option to clean up
    if input("Do you want to clean up all test files? (y/n): ").lower() == 'y':
        for file_path in created_files:
            if os.path.exists(file_path):
                os.remove(file_path)
        print("All test files removed.")

def simulate_ransomware_markers(test_dir):
    """Create typical ransomware marker files to test detection."""
    
    # Common ransomware marker files
    marker_files = [
        "README_TO_DECRYPT.txt",
        "HOW_TO_DECRYPT_FILES.html",
        "YOUR_FILES_ARE_ENCRYPTED.txt",
        "DECRYPT_INSTRUCTION.html",
        "RECOVERY_KEY.txt"
    ]
    
    # Sample content (clearly marked as test)
    sample_content = """
    THIS IS A TEST FILE - NOT ACTUAL RANSOMWARE
    
    This file was created to test ransomware detection systems.
    No encryption has occurred. This is only a simulation.
    
    If you're seeing this file and didn't create it yourself,
    someone is testing security monitoring on this system.
    """
    
    print(f"Creating ransomware marker test files in: {test_dir}")
    
    # Create test directory if it doesn't exist
    if not os.path.exists(test_dir):
        os.makedirs(test_dir)
    
    # Create each marker file
    created_files = []
    for filename in marker_files:
        file_path = os.path.join(test_dir, filename)
        with open(file_path, 'w') as f:
            f.write(sample_content)
        created_files.append(file_path)
        print(f"Created marker file: {file_path}")
    
    input("Press Enter to remove test files...")
    
    # Clean up
    for file_path in created_files:
        if os.path.exists(file_path):
            os.remove(file_path)
    print("All test files removed.")

def rename_file_extensions(test_dir, num_files=10):
    """Create files and rename them to ransomware extensions."""
    
    # Common ransomware extensions
    ransomware_extensions = [
        ".encrypted", ".crypto", ".locked", ".ransom", ".crypt",
        ".enc", ".pay", ".wallet"
    ]
    
    print(f"Creating extension change test in: {test_dir}")
    
    # Create test directory if it doesn't exist
    if not os.path.exists(test_dir):
        os.makedirs(test_dir)
    
    created_files = []
    renamed_files = []
    
    # Create test files
    for i in range(num_files):
        filename = f"test_doc_{i}.txt"
        file_path = os.path.join(test_dir, filename)
        
        with open(file_path, 'w') as f:
            f.write(f"This is test file {i} for ransomware detection testing.")
        
        created_files.append(file_path)
        print(f"Created: {file_path}")
    
    input("Press Enter to simulate encryption (rename extensions)...")
    
    # Rename files with ransomware extensions
    for file_path in created_files:
        if os.path.exists(file_path):
            # Get random ransomware extension
            new_ext = random.choice(ransomware_extensions)
            new_path = os.path.splitext(file_path)[0] + new_ext
            
            os.rename(file_path, new_path)
            renamed_files.append(new_path)
            print(f"Renamed: {file_path} -> {new_path}")
    
    input("Press Enter to remove test files...")
    
    # Clean up
    for file_path in renamed_files:
        if os.path.exists(file_path):
            os.remove(file_path)
    print("All test files removed.")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Safe file activity simulator for testing monitoring systems")
    parser.add_argument("--test-dir", type=str, default="./ransomware_test_directory",
                        help="Directory to use for test files (should be empty)")
    parser.add_argument("--test-type", type=str, choices=["activity", "markers", "extensions", "all"],
                        default="all", help="Type of test to run")
    parser.add_argument("--intensity", type=int, default=2, choices=range(1, 11),
                        help="Intensity of file operations (1-10)")
    parser.add_argument("--duration", type=int, default=30,
                        help="Duration of test in seconds")
    
    args = parser.parse_args()
    
    # Run the selected test(s)
    if args.test_type in ["activity", "all"]:
        simulate_file_activity(args.test_dir, args.intensity, args.duration)
    
    if args.test_type in ["markers", "all"]:
        simulate_ransomware_markers(args.test_dir)
    
    if args.test_type in ["extensions", "all"]:
        rename_file_extensions(args.test_dir)