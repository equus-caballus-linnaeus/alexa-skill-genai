#!/bin/bash

set -e

echo "🚀 Alexa GenAI Deployment Script"
echo "================================="
echo ""

# カラー定義
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# .envファイルの存在確認
if [ ! -f "lambda/.env" ]; then
    echo -e "${RED}❌ ERROR: lambda/.env not found${NC}"
    echo "Please create lambda/.env from lambda/.env.sample"
    exit 1
fi

# .envがgit追跡されていないか確認
if git ls-files --error-unmatch lambda/.env 2>/dev/null; then
    echo -e "${RED}❌ ERROR: lambda/.env is being tracked by git!${NC}"
    echo "Please remove it from git:"
    echo "  git rm --cached lambda/.env"
    exit 1
fi

# 現在のブランチを確認
BRANCH=$(git branch --show-current)
if [ "$BRANCH" != "main" ]; then
    echo -e "${YELLOW}⚠️  Warning: You are not on 'main' branch (current: $BRANCH)${NC}"
    read -p "Continue anyway? (y/n) " -n 1 -r
    echo
    if [[ ! $REPLY =~ ^[Yy]$ ]]; then
        exit 1
    fi
fi

# コミット状態確認
if [ -n "$(git status --porcelain)" ]; then
    echo -e "${YELLOW}⚠️  Warning: You have uncommitted changes${NC}"
    git status --short
    echo ""
    read -p "Commit these changes? (y/n) " -n 1 -r
    echo
    if [[ $REPLY =~ ^[Yy]$ ]]; then
        read -p "Commit message: " COMMIT_MSG
        git add -A
        git commit -m "$COMMIT_MSG"
    else
        echo "Please commit or stash your changes first"
        exit 1
    fi
fi

echo ""
echo "📦 Deployment targets:"
echo "  1) GitHub only (backup, no secrets)"
echo "  2) Alexa Console only (with .env, for testing)"
echo "  3) Both (GitHub backup + Alexa deployment)"
echo ""
read -p "Select option (1-3): " OPTION

case $OPTION in
    1)
        echo ""
        echo -e "${GREEN}📤 Pushing to GitHub...${NC}"
        git push origin main
        echo -e "${GREEN}✅ GitHub backup complete${NC}"
        ;;
    2)
        echo ""
        echo -e "${GREEN}📤 Pushing to Alexa Console...${NC}"
        git push alexa main:master
        echo -e "${GREEN}✅ Alexa deployment complete${NC}"
        echo "Wait 2-3 minutes for Lambda to update"
        ;;
    3)
        echo ""
        echo -e "${GREEN}📤 Pushing to GitHub...${NC}"
        git push origin main
        echo -e "${GREEN}✅ GitHub backup complete${NC}"
        echo ""
        echo -e "${GREEN}📤 Pushing to Alexa Console...${NC}"
        git push alexa main:master
        echo -e "${GREEN}✅ Alexa deployment complete${NC}"
        echo "Wait 2-3 minutes for Lambda to update"
        ;;
    *)
        echo -e "${RED}Invalid option${NC}"
        exit 1
        ;;
esac

echo ""
echo -e "${GREEN}🎉 Deployment successful!${NC}"
