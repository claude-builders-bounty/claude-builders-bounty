import subprocess
import sys

def get_git_commits():
    try:
        result = subprocess.run(
            ["git", "log", "--pretty=format:%s"],
            capture_output=True,
            text=True,
            check=True
        )
        return result.stdout.splitlines()
    except Exception as e:
        print(f"Error reading git log: {e}", file=sys.stderr)
        return []

def generate_changelog():
    commits = get_git_commits()
        
    print("# Changelog\n")
    print("All notable changes to this project will be documented in this file.\n")
    
    features = []
    fixes = []
    others = []
    
    for commit in commits:
        if commit.startswith("feat"):
            features.append(commit)
        elif commit.startswith("fix"):
            fixes.append(commit)
        else:
            others.append(commit)
            
    if features:
        print("## Features")
        for f in features:
            print(f"- {f}")
        print()
        
    if fixes:
        print("## Bug Fixes")
        for fx in fixes:
            print(f"- {fx}")
        print()
        
    if others:
        print("## Other Changes")
        for o in others:
            print(f"- {o}")
        print()

if __name__ == "__main__":
    generate_changelog()
