export interface ApiParseTask {
    id: number
    sourcefile: string
    targetfile: string
    option: string
}

export interface ApiParseFinishTask {
    id: number
    targetfile: string
    option: string
    finishtime: string
}

export interface ApiParseTaskInput {
    sourcefile: string
    targetfile: string
    option: string
}

export const newTaskFormatSupport: string[] = ['pdf'];

export function filterSupportedFiles(inputFilePaths: string[]): string[] {
    // Filter the input file paths to only include supported formats
    return inputFilePaths.filter(filePath => {
        const fileExtension = filePath.split('.').pop()?.toLowerCase();
        return fileExtension && newTaskFormatSupport.includes(fileExtension);
    });
}
