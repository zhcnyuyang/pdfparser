export interface ApiParseTask {
    id: number
    sourcefile: string
    targetfile: string
    targfile?: string
    curprogress?: number
    stage?: string
    option: string
}

export interface ApiParseFinishTask {
    id: number
    sourcefile?: string
    targetfile: string
    targfile?: string
    option: string
    finishtime: string
}

export interface ApiParseTaskInput {
    sourcefile: string
    targetfile: string
    option: string
}

export const newTaskFormatSupport: string[] = ['pdf', 'md', 'docx', 'epub'];

export const parseOutputFormats = [
    { extension: 'epub', label: 'EPUB' },
    { extension: 'md', label: 'Markdown' },
    { extension: 'docx', label: 'DOCX' },
    { extension: 'tex', label: 'LaTeX (.tex)' },
] as const;

export function filterSupportedFiles(inputFilePaths: string[]): string[] {
    // Filter the input file paths to only include supported formats
    return inputFilePaths.filter(filePath => {
        const fileExtension = filePath.split('.').pop()?.toLowerCase();
        return fileExtension && newTaskFormatSupport.includes(fileExtension);
    });
}
